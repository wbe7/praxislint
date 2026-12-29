"""Spread candidate locations across files. A literal occurrence is not a dependency."""
from array import array
from itertools import islice
from pathlib import PurePosixPath
from collections import Counter, deque

from assessment import fields, require, text
import discovery
import depth
import evidence


def literal(term):
    require(text(term)==term and term.isprintable() and 2<=len(term)<=128,
            'Supply one printable literal of 2 to 128 characters')
    return term.casefold()


def _numbers(lines,needle):
    return (n for n,line in enumerate(lines,1) if needle in line.casefold())


def _rounds(files):
    """One matching line per file per round in stable path order."""
    scans=deque((path,iter(files[path])) for path in sorted(files))
    while scans:
        path,current=scans.popleft()
        hit=next(current,None)
        if hit is not None:
            yield path,hit
            scans.append((path,current))


def matches(files, term):
    needle=literal(term)
    yield from _rounds({path:_numbers(lines,needle) for path,lines in files.items()})


def _index(body,needle):
    # Count and paginate without retaining every source line in the snapshot.
    if needle not in body.casefold():
        return ()
    return array('I',_numbers(discovery.git_lines(body),needle))


# Only on explicit request. Do not displace files in default trace discovery.
EXTRA_SOURCE={'.c','.cc','.cpp','.h','.hpp','.cs','.dart','.swift','.m','.mm',
              '.tf','.hcl','.scala','.ex','.exs','.php','.sh','.lua','.zig','.kts'}


def locate(repo,revision,request):
    fields(request,'term','limit paths cursor')
    term=literal(request['term'])
    limit=request.get('limit',40)
    require(type(limit) is int and 1<=limit<=500,'Use a page size of 1 to 500')
    allowed=None
    if 'paths' in request:
        names=request['paths']
        require(isinstance(names,list) and names and
                all(isinstance(p,str) and evidence.safe_path(p) for p in names) and
                len(names)==len(set(names)),
                'Expected a nonempty list of exact permitted paths')
        allowed=set(names)
    stats=Counter()
    def eligible(name):
        if allowed is None:
            return depth.include(name)
        return name in allowed and (depth.include(name) or
                (evidence.safe_path(name) and PurePosixPath(name).suffix.lower() in EXTRA_SOURCE))
    files={name:_index(body,term) for name,body in discovery.blobs(repo,revision,stats,select=eligible)}
    missing=sorted(allowed-files.keys()) if allowed else []
    context=discovery.fingerprint(['praxislint-locations-1','git-lf',revision,term,
                                   sorted(allowed) if allowed else None,sorted(files)])
    start=0
    if 'cursor' in request:
        cursor=request['cursor']
        fields(cursor,'offset token')
        start=cursor['offset']
        require(type(start) is int and start>0 and
                cursor['token']==discovery.fingerprint([context,start]), 'Stale or invalid cursor')
    total=sum(map(len,files.values()))
    require(start==0 or start<total,'Past last occurrence')
    hits=[dict(path=name,line=n) for name,n in islice(_rounds(files),start,start+limit)]
    end=start+len(hits)
    more=None if end==total else dict(offset=end,token=discovery.fingerprint([context,end]))
    return dict(format='praxislint-locations-1',revision=revision,offset=start,total=total,
                candidates=hits,next=more,missing=missing,stats=dict(stats))
