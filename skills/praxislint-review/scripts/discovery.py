"""Read a bounded set of Git blobs, without checkout, filters or project code."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import PurePosixPath
import re
import subprocess
import sys

SENSITIVE = re.compile(
    r'(?:^|[./ _-])(?:env|secrets?|tokens?|credentials?|passwords?|passwd|private[-_]?key|'
    r'id_rsa|id_ed25519|id_ecdsa|ssh|aws|npmrc|netrc|pem|key|apikey|p12|pfx|kubeconfig)(?:$|[./ _-])|'
    r'[a-z0-9]{32,}|(?:ghp_|github_pat_|glpat-|sk-|akia)[a-z0-9_-]{12,}', re.I)

def sensitive(value):
    return SENSITIVE.search(value.translate(str.maketrans('+()', '   ')))


def git_lines(body):
    """One address per LF and per final unterminated line, as in survey.source_lines."""
    return body.replace('\r\n', '\n').removesuffix('\n').split('\n') if body else []


MAX_BYTES = 512 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_FILES = 5000
MAX_ENTRIES = 4000
SKIP = {'node_modules','vendor','dist','build','target','fixtures','tests','test',
        '__tests__','examples','testdata','generated','.venv','.git'}
EVIDENCE_EXCLUDE = SKIP - {'test', 'tests', '__tests__'}
SOURCES = {'.py','.go','.js','.ts','.jsx','.tsx','.rs','.java','.rb','.kt'}
ROUTE = re.compile(
    r"""(?m)^[ \t]*@?([\w.]+)\.(get|post|put|patch|delete|head|options)\(\s*["'`]((?:/[\w./:~{}*<>-]*)?)["'`]""",
    re.I)
FUNCTION = re.compile(r'(?m)^(?:async )?def ([a-zA-Z]\w*)\(')
COMMAND = re.compile(r"""(?m)^[ \t]*(?:(?:[A-Za-z_]\w*[ \t]*=[ \t]*)?[\w.]+\.add_parser\(|Use:\s*)\s*["']([\w-]+)""")
LABEL = re.compile(r'[\w. /:-]{1,100}')


def candidate_path(path):
    """Shared evidence path grammar, also available in standalone discovery."""
    return (0 < len(path) <= 320 and path.isprintable()
            and re.fullmatch(r'[\w. /+()-]+', path)
            and not set(path.lower().split('/')) & (EVIDENCE_EXCLUDE | {'', '.', '..'}))


def fingerprint(inventory):
    data = json.dumps(inventory, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(data).hexdigest()


def git(repo, *args, data=None):
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0')
    try:
        return subprocess.run(['git','--no-lazy-fetch','--no-replace-objects','-C',repo,*args],
                              input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True, env=env).stdout
    except subprocess.CalledProcessError as exc:
        raise ValueError('Cannot read local Git snapshot. Check repository, commit and Git support for --no-lazy-fetch') from exc


def eligible(path):
    p = PurePosixPath(path.lower())
    if SKIP.intersection(p.parts) or re.search(r'(^test_|_test\.|\.(test|spec)\.)', p.name):
        return False
    return (p.suffix in SOURCES or p.name in {'commands.json','catalog.json','werf.yaml',
            '.gitlab-ci.yml','dockerfile'} or
            (p.parts[:2] == ('.github','workflows') and p.suffix in {'.yml','.yaml'}))


def blobs(repo, revision, stats, select=eligible, *, include_pages=False, include_manifests=False):
    if not re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', revision):
        raise ValueError('Expected full commit ID')
    if not repo or git(repo, 'rev-parse', '--show-prefix') != b'\n':
        raise ValueError('Use the authorized repository root, not a subdirectory')
    # A 40-digit prefix can resolve successfully in a SHA-256 repository.
    if git(repo, 'rev-parse', '--verify', revision).strip() != revision.encode():
        raise ValueError('Expected full commit ID')
    if git(repo, 'cat-file', '-t', revision).strip() != b'commit':
        raise ValueError('Expected a commit')
    tree = git(repo, 'ls-tree', '-rlz', revision)
    pending = []
    size = 0
    items = tree.split(b'\0')
    if include_pages:
        # Extra pages cannot evict or renumber earlier candidates under a cap.
        items.sort(key=lambda item:item.lower().endswith((b'.html',b'.htm')))
    if include_manifests:
        import evidence
        from manifest_commands import FILES
        ends = {name.encode() for name in FILES}
        # Stable sort after pages so package metadata cannot displace earlier inputs.
        items.sort(key=lambda item: item.rpartition(b'\t')[2].rsplit(b'/',1)[-1] in ends)
    for item in items:
        if not item:
            continue
        header, raw = item.split(b'\t', 1)
        mode, _, oid, length = header.split()
        path = raw.decode('utf8', 'replace')
        page = include_pages and path.lower().endswith(('.html','.htm')) and eligible(path+'.js')
        manifest = (include_manifests and path.rsplit('/',1)[-1] in FILES
                    and eligible(path+'.js'))
        if manifest and (not evidence.safe_path(path) or path != path.strip()):
            stats['registrationLimit'] += 1
            manifest = False
        if mode not in (b'100644',b'100755'):
            stats['nonRegular'] += 1
        elif not path.isprintable() or '\ufffd' in path or not (select(path) or page or manifest):
            stats['filtered'] += 1
        elif sensitive(path):
            stats['redacted'] += 1
        elif int(length) > MAX_BYTES or size+int(length) > MAX_TOTAL or len(pending) >= MAX_FILES:
            stats['overLimit'] += 1
        else:
            size += int(length)
            pending.append((path, oid, int(length)))
    if not pending:
        return
    data = git(repo,'cat-file','--batch', data=b''.join(oid+b'\n' for _,oid,_ in pending))
    pos = 0
    for path, oid, length in pending:
        end = data.index(b'\n', pos)
        if data[pos:end].split() != [oid,b'blob',str(length).encode()]:
            raise ValueError('Incomplete Git snapshot')
        body = data[end+1:end+1+length]
        pos = end + length + 2
        if b'\0' in body:
            stats['binary'] += 1
            continue
        stats['read'] += 1
        yield path, body.decode('utf8','replace')


def signals(path, body):
    """Surface, tentative group, label, location. Never infer risk or compliance."""
    p = PurePosixPath(path)
    if p.suffix == '.json':
        try:
            rows = json.loads(body)
        except (ValueError, RecursionError):
            return
        if isinstance(rows, list):
            for n, row in enumerate(rows):
                if not isinstance(row,dict):
                    continue
                name, method = row.get('name'), row.get('method')
                if isinstance(name,str) and LABEL.fullmatch(name) and method in ('GET','POST','PUT','PATCH','DELETE'):
                    yield 'command',method,method+' '+name, f'#/{n}'
        return
    if p.suffix not in SOURCES:
        yield 'delivery',p.name,p.name,''
        return
    def loc(m):
        return ':' + str(body.count('\n', 0, m.start())+1)
    if p.name in ('main.go','main.rs','main.py','__main__.py','cli.py','cli.go'):
        yield 'entry',p.stem,str(p.parent.name or p.name),''
    if 'routes' in p.parts and p.suffix in {'.tsx','.jsx'}:
        yield 'screen',p.stem,p.stem,''
    for m in ROUTE.finditer(body):
        receiver, verb, route = m.groups()
        if route or m[0].lstrip().startswith('@'):
            yield 'http',receiver,verb.upper()+' '+(route or '<mount>'),loc(m)
    for m in FUNCTION.finditer(body):
        name = m[1]
        if name.endswith(('_task','_job')) or {'tasks','jobs','workers'}.intersection(p.parts):
            yield 'worker',name,name,loc(m)
    for m in COMMAND.finditer(body):
        yield 'command',m[1],m[1],loc(m)
    if p.suffix == '.py' and re.search(r"""(?m)^if __name__\s*==\s*['"]__main__['"]""", body):
        yield 'script',p.stem,p.stem,''


def discover(repo, revision, *, registrations=False):
    stats, entries, groups = Counter(), [], defaultdict(list)
    extra = {}
    if registrations:
        from registrations import sites, grouped_receivers
        import manifest_commands
        stats['registrationsV1'] = 1

    def add(path, surface, group, label, source, *, relative=False):
        if sensitive(label) or sensitive(group):
            stats['redacted'] += 1
            return
        # Sensitive paths were already removed when reading the blobs.
        if not candidate_path(path) or path != path.lstrip():
            stats['unsupportedPathEntries'] += 1
        key = 'E'+str(len(entries)+1)
        entries.append(dict(id=key, surface=surface, label=label, source=source))
        groups[path, surface+' '+group].append(key)
        if surface == 'http' and relative:
            entries[-1]['routeScope'] = 'relative-prefix-unverified'

    def remember(surface, label, source, path):
        key = (surface, label, source)
        if key in extra:
            stats['registrationRepeated'] += 1
        elif len(extra) >= MAX_ENTRIES:
            stats['truncated'] += 1
            return False
        else:
            extra[key] = path
        return True

    for path, body in blobs(repo, revision, stats, include_pages=registrations,
                            include_manifests=registrations):
        if registrations and path.rsplit('/',1)[-1] in manifest_commands.FILES:
            for surface, label in manifest_commands.commands(path, body, stats):
                if not remember(surface, label, path, path):
                    break
            continue
        relative = grouped_receivers(body) if registrations and path.endswith('.go') else set()
        expected = set()
        if not path.lower().endswith(('.html','.htm')):
            for surface, group, label, suffix in signals(path, body):
                if len(entries) >= MAX_ENTRIES:
                    stats['truncated'] += 1
                    break
                add(path,surface,group,label,path+suffix,relative=group in relative)
                if registrations and surface=='command' and path.endswith('.py'):
                    expected.add((label,suffix))
        if registrations:
            for surface,label,line in sites(path,body,stats):
                source = f'{path}:{line}'
                if surface=='command':
                    expected.discard((label,':'+str(line)))
                if not remember(surface, label, source, path):
                    break
            if expected:
                stats['registrationConflict'] += len(expected)
    seen = {(e['surface'],e['label'],e['source']) for e in entries}
    for (surface,label,source),path in extra.items():
        if (surface,label,source) in seen:
            continue
        if len(entries)>=MAX_ENTRIES:
            stats['truncated'] += 1
            break
        add(path,surface,label,label,source)
        stats['additional'] += 1
        if surface=='unresolved':
            stats['unresolved'] += 1
    inventory = dict(revision=revision, entries=entries, stats=dict(stats))
    operations = [dict(component=p, operation=name, entries=ids, paths=list(ids))
                  for (p,name),ids in groups.items()]
    return dict(inventory=inventory, inventoryDigest=fingerprint(inventory),
                audit=dict(mode='audit',revision=revision,window='snapshot',
                           kinds=['product','change','agent','maturity'],operations=operations))


def parser_args(parser):
    parser.add_argument('--registrations',action='store_true',
                        help=('Experimental static hints, including HTML downloads, package.json bin '
                              'and composer.json bin. Inspect npm scripts (start, build) manually '
                              'without running or copying them. Verify every entry.'))
    parser.epilog = ('inventory.stats.redacted counts skipped files and filtered candidate events, '
                     'not unique routes. Even zero does not prove coverage. Compare independent local '
                     'registrations with the map. Record a verified omission under an opaque path in '
                     'audit.operations or leave an open gap. Keep sensitive values out.')
    parser.add_argument('repo')
    parser.add_argument('revision', help='Full local commit ID')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser_args(parser)
    args = parser.parse_args()
    if args.registrations:
        # The isolated skill command loads its sibling from the trusted bundle.
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        json.dump(discover(args.repo,args.revision,registrations=args.registrations), sys.stdout, ensure_ascii=False, indent=2)
    except (ValueError, OSError) as err:
        parser.error(str(err))
