"""Balance review effort and flag missing evidence without evaluating a project."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
import re

import discovery
import evidence
import flow_sources
from assessment import require
from deep_audit import RISKS

LENSES = {
    'forward': 'От публичного входа проследи основной эффект до потребителя. Сверь контракт, отказ и повтор.',
    'reverse': 'Начни с наблюдаемого результата. Проследи назад, кто его пишет, что происходит при сбое, опоздании и восстановлении.',
    'gap': 'Проверь пропущенные операции и связанные источники. Разбери границу между компонентами и соседний штатный сценарий.',
}
DECLARATION = re.compile(
    r'(?m)^[ \t]*//go:embed[ \t]+([^\r\n]+)|'
    r"""(?:include_(?:str|bytes)!\(\s*|(?:from|import)\s+|require\(\s*)['"](\.?[\w. /()-]+\.(?:json|ya?ml|graphql|proto|sql))['"]"""
)


def ordered(paths, critical=(), reverse=False):
    """Rotate components, then operations within a component, in each risk tier."""
    critical=set(critical)
    counts=Counter()
    ranked=[]
    for p in paths:
        tier=-1 if p['key'] in critical else RISKS.index(p['risk'])
        key=tier,p['component'],p['operation']
        primary=('worker','screen','entry') if reverse else ('http','command','entry')
        ranked.append((tier,counts[key],int(p.get('surface') not in primary),p))
        counts[key]+=1
    result=[]
    per_component=Counter()
    for tier,_,_,p in sorted(ranked,key=lambda r:r[:3]):
        key=tier,p['component']
        result.append((tier,per_component[key],p))
        per_component[key]+=1
    return [p for _,_,p in sorted(result,key=lambda r:r[:2])]


def divide(total, parts):
    require(type(total) is int and total>=0 and type(parts) is int and parts>0,'Invalid allocation')
    q,r=divmod(total,parts)
    return [q+int(i<r) for i in range(parts)]


def sample(paths, reviewers, byte_limit, read_limit):
    """A bounded pilot. Reserve one fifth for a fresh look at unvisited paths."""
    require(type(reviewers) is int and 1<=reviewers<=8,'Expected 1..8 reviewers')
    require(len(paths)>=reviewers,'Use at most one primary reviewer per path')
    require(all(type(n) is int and n>=reviewers+1 for n in (byte_limit,read_limit)),
            'Allow each reviewer and follow-up to read')
    def shares(total):
        reserve=max(1,total//5)
        return divide(total-reserve,reviewers)+[reserve]
    buckets=[[] for _ in range(reviewers)]
    taken=set()
    sequences=[iter(ordered(paths,reverse=bool(i%2))) for i in range(reviewers)]
    while len(taken)<len(paths):
        before=len(taken)
        for group,seq in zip(buckets,sequences):
            p=next((p for p in seq if p['key'] not in taken),None)
            if p:
                group.append(p['key'])
                taken.add(p['key'])
        require(len(taken)>before,'Duplicate path key')
    return [dict(lens='gap' if i==reviewers else ('reverse' if i%2 else 'forward'),
                 paths=ids,bytes=b,reads=r) for i,(ids,b,r) in enumerate(
                 zip(buckets+[[]],shares(byte_limit),shares(read_limit)))]


def remaining(paths,visited):
    taken=set(visited)
    require(taken<={p['key'] for p in paths},'Unknown visited path')
    return [p['key'] for p in ordered(paths) if p['key'] not in taken]


EMBED = re.compile(r'(?:"([^"\\]*)"|\x60([^\x60]*)\x60|([^\s"\x60]+))(?:[ \t]+|$)')


def literals(match):
    if match[2]:
        return [match[2]]
    raw=match[1].strip()
    pos=0
    names=[]
    while pos<len(raw):
        part=EMBED.match(raw,pos)
        if not part:
            return ['']
        names.append(next(v for v in part.groups() if v is not None))
        pos=part.end()
    return names or ['']


def inspect(paths,files,expected=()):
    """Inspect a filtered read window. Retain locations, never source text."""
    sources=defaultdict(list)
    unresolved=0
    for p in paths:
        locations=[p.get('source','')]
        if 'source' in p.get('context',{}):
            locations.append(p['context']['source'])
        for ref in dict.fromkeys(locations):
            if ref == p.get('context',{}).get('source'):
                declared = list(flow_sources.declaration_addresses(ref))
                if all(declared):
                    for name, _, _ in declared:
                        if p['key'] not in sources[name]:
                            sources[name].append(p['key'])
                    continue
            name=re.split(r':\d+(?:[-–]\d+)?$|#/',ref,maxsplit=1)[0]
            if not name or not evidence.safe_path(name):
                unresolved+=1
                continue
            if p['key'] not in sources[name]:
                sources[name].append(p['key'])
    contracts=defaultdict(set)
    for name in expected:
        if isinstance(name,str) and evidence.safe_path(name):
            contracts[name]
        else:
            unresolved+=1
    for name,body in files.items():
        if not evidence.safe_path(name):
            continue
        if 'contract' in evidence.path_kinds(name):
            contracts[name]
        if PurePosixPath(name).suffix not in discovery.SOURCES:
            continue
        if isinstance(body,list):
            body='\n'.join(body)
        for match in DECLARATION.finditer(body):
            for value in literals(match):
                path=PurePosixPath(value)
                target=str(PurePosixPath(name).parent/path)
                if not value or path.is_absolute() or not evidence.safe_path(target):
                    unresolved+=1
                    continue
                contracts[target].add(name)
    rows=[]
    for name in sorted(set(contracts)|sources.keys()):
        rows.append(dict(file=name,available=name in files,paths=sources.get(name,[]),
                         consumers=sorted(contracts.get(name,())),contract=name in contracts
                         or 'contract' in evidence.path_kinds(name) or name.endswith('.json')))
    return dict(files=rows,unresolved=unresolved,
                missing=[r['file'] for r in rows if not r['available']])


def source_lines(body):
    # Git line numbers count LF and a final unterminated line. Form feed
    # and Unicode text separators inside a comment do not start a new line.
    return body.count('\n') + int(bool(body) and not body.endswith('\n'))


def check_declarations(repo, revision, plan, files, covered, stats):
    # Reuse the filtered snapshot. Read further explicit references in their
    # own bounded window so exclusions cannot displace assignments or contracts.
    names = {address[0] for _, value in flow_sources.declarations(plan)
             for address in flow_sources.declaration_addresses(value) if address}
    bounds = {name: source_lines(files[name]) for name in names if name in files}
    missing = {name for name in names if name not in files and not covered(name)}
    if missing:
        extra = Counter()
        for name, body in discovery.blobs(repo, revision, extra, select=missing.__contains__):
            bounds[name] = source_lines(body)
        stats['mapRead'] = extra['read']
    return flow_sources.check_declarations(plan, bounds)


def boundary_review(plan, files):
    """Compare locations, never infer that a line covers an effect."""
    import registrations
    entries = {row['id']:row['source'] for row in plan['inventory']['entries']}
    refs = defaultdict(list)
    for kind, rows in (('operation',plan['audit']['operations']), ('exclusion',plan.get('excluded',[]))):
        for n,row in enumerate(rows,1):
            locations = {entries[k] for k in row['entries']}
            for address in flow_sources.declaration_addresses(row.get('source','')):
                if address and address[1] == address[2]:
                    locations.add(f'{address[0]}:{address[1]}')
            for at in locations:
                refs[at].append(f'{kind}/{n}')
    stats = Counter()
    hints = {}
    for path, body in files.items():
        if not discovery.eligible(path) or not evidence.safe_path(path):
            continue
        for kind, name, line, signature in registrations.boundary_sites(path, body, stats):
            if not registrations.NAME.fullmatch(name) or discovery.sensitive(name):
                stats['omitted'] += 1
                continue
            if stats['locations'] >= 256:
                return dict(sites=list(hints.values()), stats=dict(stats), truncated=True)
            stats['locations'] += 1
            key = (path, kind, name, signature or line)
            at = f'{path}:{line}'
            hint = hints.setdefault(key, dict(kind=kind, label=name, locations={}))
            hint['locations'][at] = refs[at]
    return dict(sites=list(hints.values()), stats=dict(stats), truncated=False)


def collect(repo,revision,paths,*,plan=None,boundaries=None):
    stats=Counter()
    paths=list(paths)
    def select(name):
        return evidence.safe_path(name) and (discovery.eligible(name) or
                                              'contract' in evidence.path_kinds(name))
    files=dict(discovery.blobs(repo,revision,stats,select=select))
    if boundaries is not None:
        boundaries.update(boundary_review(plan, files))
    result=inspect(paths,files)
    # Second bounded read only for declared or mapped inputs outside the initial filter.
    needed={name for name in result['missing'] if not select(name)}
    if needed:
        extra=Counter()
        files.update(discovery.blobs(repo,revision,extra,select=needed.__contains__))
        for k in ('overLimit','binary','read'):
            stats[k]+=extra[k]
        result=inspect(paths,files)
    if plan is not None:
        result['mapSources'] = check_declarations(
            repo, revision, plan, files, lambda name: name in needed or select(name), stats)
    return dict(result,stats=dict(stats),shared=mechanisms(paths,files))


def contracts(state):
    return [row for row in state.get('inventoryCheck',{}).get('files',[]) if row['contract']]


def coverage(state):
    """A declaration, a queued review and a confirmed reading are distinct."""
    last={}
    for record in state['history']:
        for item in record['reply'].get('materials',[]):
            last[item['file']]=item
    opened=[]
    for row in contracts(state):
        if last.get(row['file'],{}).get('status') not in ('checked','excluded'):
            opened.append(row['file'])
    return dict(total=len(contracts(state)),open=opened,observations=list(last.values()))


def mechanisms(paths, files):
    """Group candidate handlers by file and literal name. Never transfer a verdict."""
    cache={}
    groups=defaultdict(list)
    for path in paths:
        ref=path.get('source','')
        name,_,suffix=ref.partition('#/')
        kind=path.get('surface')
        if kind=='command' and suffix.isdecimal() and name in files:
            # A command catalog shares plumbing, even when its resource schemas differ.
            groups['catalog',name,'dispatcher'].append(path['key'])
            continue
        name,_,number=ref.rpartition(':')
        if kind!='http' or name not in files or not re.fullmatch('[1-9][0-9]{0,7}',number):
            continue
        if name not in cache:
            cache[name]=discovery.git_lines(files[name]) if isinstance(files[name],str) else files[name]
        lines=cache[name]
        n=int(number)-1
        if n>=len(lines):
            continue
        handler=None
        if name.endswith('.go'):
            handler=re.search(r',\s*([\w.]+)\s*\)\s*$',lines[n])
        elif name.endswith('.py'):
            for row in lines[n+1:n+10]:
                if not row.strip() or row.lstrip().startswith(('@','#')):
                    continue
                handler=re.match(r'\s*(?:async\s+)?def\s+(\w+)\s*\(',row)
                break
        if handler:
            groups['handler',name,handler[1]].append(path['key'])
    return [dict(kind=k,file=name,name=symbol,paths=keys)
            for (k,name,symbol),keys in groups.items()
            if len(keys)>1 and evidence.safe_path(name) and evidence.safe_path(symbol)]


def grouped(paths, shared):
    """Keep handler aliases together. Within a dispatcher, balance resource families."""
    by_key={key:i for i,row in enumerate(shared) for key in row['paths']}
    buckets=defaultdict(list)
    for p in paths:
        n=by_key.get(p['key'])
        if n is None:
            identity=('one',p['key'])
        elif shared[n]['kind']=='handler':
            identity=('handler',n)
        else:
            words=p.get('label','').split()
            identity=('resource',n,words[1] if len(words)>1 else p['key'])
        buckets[identity].append(p)
    return list(buckets.values())


def annotations(shared, keys):
    """Give one owner the common check, preserving each path's own contract."""
    selected=set(keys)
    result=[]
    for row in shared:
        local=[k for k in row['paths'] if k in selected]
        if local:
            result.append(dict(row,paths=local,owner=row['paths'][0] in selected))
    return result


def partition(paths,files,reviewers,byte_limit,read_limit):
    """Fixed parallel arms without a gap reserve, for repeated comparisons."""
    require(type(reviewers) is int and 1<=reviewers<=8,'Expected 1..8 reviewers')
    require(len(paths)>=reviewers and len({p['key'] for p in paths})==len(paths),'Check path count and IDs')
    require(all(type(n) is int and n>=reviewers for n in (byte_limit,read_limit)),'Insufficient budget')
    shared=mechanisms(paths,files)
    units=sorted(grouped(ordered(paths),shared),key=len,reverse=True)
    while len(units)<reviewers:
        largest=max(units,key=len)
        units.append(largest[len(largest)//2:])
        del largest[len(largest)//2:]
    batches=[[] for _ in range(reviewers)]
    for unit in units:
        min(batches,key=len).extend(unit)
    jobs=[]
    for i,(group,b,r) in enumerate(zip(batches,divide(byte_limit,reviewers),divide(read_limit,reviewers))):
        paths_by_key={p['key']:(p.get('label') or ' · '.join((p['component'],p['operation'],p['path'])))+
                      ' · '+p['source'] for p in ordered(group,reverse=bool(i%2))}
        jobs.append(dict(bytes=b,reads=r,paths=paths_by_key,shared=annotations(shared,paths_by_key)))
    return jobs


def batches(paths,critical,size,shared):
    """Prefer whole handler groups without elevating adjacent lower-risk paths."""
    tiers=defaultdict(list)
    for p in paths:
        tiers['critical' if p['key'] in critical else p['risk']].append(p)
    part=[]
    for selected in tiers.values():
        for group in grouped(selected,shared):
            if part and len(part)+len(group)>size:
                yield part
                part=[]
            while len(group)>size:
                yield group[:size]
                group=group[size:]
            part.extend(group)
    if part:
        yield part
