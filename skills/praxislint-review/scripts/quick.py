"""Prepare a local PR comparison. Only a reviewer can attribute an effect."""
from collections import defaultdict

import assessment
import discovery
import evidence


# Quick only. A lockfile or checksum change can matter even without a manifest diff.
_DEPENDENCY_FILES = {
    'go.sum', 'go.work.sum', 'package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock',
    'pnpm-lock.yaml', 'bun.lock', 'bun.lockb', 'deno.lock', 'uv.lock', 'poetry.lock',
    'pdm.lock', 'pipfile.lock', 'pylock.toml', 'cargo.lock', 'gemfile.lock',
    'composer.lock', 'gradle.lockfile', 'packages.lock.json', 'package.resolved',
    'podfile.lock', 'pubspec.lock', 'mix.lock', '.terraform.lock.hcl',
}


def configure(actions):
    parser = actions.add_parser('quick', help='List changed paths at two pinned commits for a PR review')
    parser.add_argument('--repo', required=True, help='Authorized local Git root')
    parser.add_argument('--revision', required=True, help='Full head commit ID')
    parser.add_argument('--base', help='Full review start commit ID (an ancestor of the head)')
    parser.add_argument('--report', action='store_true',
                        help='Check an onlyNew diff report from stdin against this comparison')


def _commit(repo, oid, size):
    if not evidence.commit_id(oid) or len(oid) != size:
        raise ValueError('Expected a full commit ID for this repository')
    if discovery.git(repo, 'cat-file', '-t', oid).strip() != b'commit':
        raise ValueError('Expected a commit')


def _paths(repo, base, revision):
    # Compare trees without checkout, content conversion or heuristic rename detection.
    data = discovery.git(repo, 'diff-tree', '-r', '--no-commit-id', '--raw', '-z',
                         '--no-ext-diff', '--no-textconv', '--no-renames', '--no-abbrev',
                         '--ignore-submodules=none', base, revision, '--')
    fields = iter(data.split(b'\0'))
    changes = []
    filtered = omitted = 0
    sides = {'A': defaultdict(list), 'D': defaultdict(list)}
    for header in fields:
        if not header:
            continue
        old, new, before, after, status = header[1:].split()
        path = next(fields).decode('utf8', 'replace')
        if not {old, new} <= {b'000000', b'100644', b'100755'} or not evidence.safe_path(path):
            filtered += 1
            continue
        if len(changes) >= evidence.MAX_CHANGES:
            omitted += 1
            continue
        kind = status.decode('ascii')
        if kind in sides:
            sides[kind][before if kind == 'D' else after].append(path)
        hints = evidence.path_kinds(path)
        if path.rsplit('/', 1)[-1].lower() in _DEPENDENCY_FILES:
            hints.add('dependencies')
        changes.append(dict(source=path, status=kind, hints=sorted(hints),
                            modeChanged=kind == 'M' and old != new))
    # A single equal blob on each side suggests a move, but cannot prove intent.
    pairs = [{'before': paths[0], 'after': sides['A'][oid][0]}
             for oid, paths in sides['D'].items() if len(paths) == len(sides['A'].get(oid, [])) == 1]
    return dict(changes=changes, filtered=filtered, omitted=omitted, sameContent=pairs)


def verify_revisions(repo, revision, base=None):
    """Check the local endpoints and their order without reading a diff."""
    if not repo or discovery.git(repo, 'rev-parse', '--is-inside-work-tree', '--show-prefix') != b'true\n\n':
        raise ValueError('Expected the authorized repository root')
    algorithm = discovery.git(repo, 'rev-parse', '--show-object-format').strip()
    size = {b'sha1': 40, b'sha256': 64}.get(algorithm)
    _commit(repo, revision, size)
    if base is None:
        return
    _commit(repo, base, size)
    try:
        discovery.git(repo, 'merge-base', '--is-ancestor', base, revision)
    except ValueError as exc:
        raise ValueError('Cannot confirm ancestry. Check the revision order and available local history') from exc


def prepare(repo, revision, base=None):
    verify_revisions(repo, revision, base)
    result = dict(format='praxislint-quick-1', base=base, revision=revision,
                  comparison='missing-base', paths=None)
    if base is None:
        return result
    paths = _paths(repo, base, revision)
    partial = paths['filtered'] or paths['omitted']
    return dict(result, comparison='partial' if partial else 'compared', paths=paths)


def report(scope, request):
    """Bind a reviewer's ordinary diff request to freshly compared endpoints."""
    if scope['comparison'] == 'missing-base':
        raise ValueError('Cannot review novelty without a base')
    if not isinstance(request, dict) or any(request.get(k) != scope[k] for k in ('revision', 'base')):
        raise ValueError('Review endpoints differ from the Git comparison')
    if request.get('mode') != 'diff' or request.get('onlyNew') is not True:
        raise ValueError('Expected a diff report with onlyNew=true')
    result = assessment.run(request, assess=True)
    for i, op in enumerate(request['operations']):
        for j, row in enumerate(op.get('observations', [])):
            if row['status'] == 'FAIL' and 'comparison' not in row:
                raise ValueError(
                    f'operations[{i}].observations[{j}] FAIL requires comparison '
                    'with before, change, after and novelty. Use novelty="unknown" '
                    'when the evidence cannot establish whether the issue is new.')
    if result['tasks'] and not scope['paths']['changes']:
        raise ValueError('No visible changes to support new tasks')
    return dict(scope, report=result)
