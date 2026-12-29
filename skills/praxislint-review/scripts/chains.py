"""Plan reading groups for a frozen set of scenarios. Hints never grant coverage."""
from collections import defaultdict
from itertools import combinations
import re

from assessment import require
from discovery import fingerprint
import flows

FORMAT = 'praxislint-chains-1'


def signals(flow):
    """Index observations, not stack conventions or project vocabulary."""
    for key in flow['paths']:
        yield 'entry', key
    for stage in flow['stages']:
        yield 'location', stage['source']
    yield 'location', flow['source']
    for row in flow.get('evidence', []):
        yield 'location', row['at']
    yield 'outcome', flow['effect'].strip().casefold()
    for word in re.findall(r'[^\W_]{3,}', flow['effect'].casefold()):
        yield 'term', word


def neighbors(index):
    """Distinctive shared clues are hypotheses, never edges in the audited map."""
    postings = defaultdict(set)
    for key, flow in index.items():
        for clue in signals(flow):
            postings[clue].add(key)
    weights = dict(entry=12, location=10, outcome=12, term=1)
    edges = defaultdict(lambda: defaultdict(list))
    for (kind, value), ids in sorted(postings.items()):
        # Bound fan-out for hubs. Two coincident words alone are weak evidence.
        if len(ids) > (min(16, max(2, len(index)//8)) if kind == 'term' else 32):
            continue
        for pair in combinations(sorted(ids), 2):
            edges[pair][kind].append(value)
    candidates = defaultdict(list)
    for (a, b), clues in edges.items():
        if set(clues) == {'term'} and len(clues['term']) < 3:
            continue
        score = sum(weights[k]*min(len(values), 4) for k, values in clues.items())
        reasons = {k: v[:4] for k, v in clues.items()}
        for key, other in ((a,b), (b,a)):
            candidates[key].append(dict(id=other, score=score, clues=reasons))
    return {k: sorted(candidates[k], key=lambda c: (-c['score'], c['id']))[:4]
            for k in index}


def partition(index, hints, workers):
    """Keep close operations together within a balanced scenario count."""
    costs = {k: len(flows.scenarios(f)) for k, f in index.items()}
    target = (sum(costs.values()) + workers - 1)//workers
    groups = [[] for _ in range(workers)]
    loads = [0]*workers
    owners = {}
    order = sorted(index, key=lambda k: (('high','medium','low').index(index[k]['risk']),
                                         -sum(c['score'] for c in hints[k]), -costs[k], k))
    for pos, key in enumerate(order):
        choices = [i for i, load in enumerate(loads) if load + costs[key] <= target]
        if loads.count(0) == len(index)-pos:
            choices = [i for i, load in enumerate(loads) if not load]
        affinity = defaultdict(int)
        for item in hints[key]:
            if item['id'] in owners:
                affinity[owners[item['id']]] += item['score']
        worker = (min(choices, key=lambda i: (-affinity[i], loads[i], i))
                  if choices else loads.index(min(loads)))
        owners[key] = worker
        groups[worker].append(key)
        loads[worker] += costs[key]
    return [dict(worker=i, operations=group, scenarios=loads[i]) for i, group in enumerate(groups)]


def plan(mapping, document, workers):
    require(isinstance(document, dict) and document.get('flows'), 'Expected confirmed flows')
    frozen = flows.compile_map(mapping, document['flows'])
    require(fingerprint(frozen) == fingerprint(document), 'Changed map or operations')
    index = {f['id']: f for f in frozen['flows']}
    require(type(workers) is int and 1 <= workers <= len(index), 'Use 1 to operation count workers')
    linked = neighbors(index)
    groups = partition(index, linked, workers)
    return dict(format=FORMAT, revision=frozen['revision'], flowDigest=fingerprint(frozen),
                groups=groups, candidates=linked, unassigned=frozen['unassigned'])


def shares(total, weights):
    """One unit per active worker, then largest remainders, ties by worker order."""
    count = len(weights)
    denominator = sum(weights)
    parts = [divmod((total-count)*weight, denominator) for weight in weights]
    result = [1+whole for whole, _ in parts]
    for i in sorted(range(count), key=lambda i: -parts[i][1])[:total-sum(result)]:
        result[i] += 1
    return result


def issue(plan, index, pending, remaining, wave, reserve, previous):
    def cost(key):
        return len(flows.scenarios(index[key])) * (2 if index[key]['risk']=='high' else 1)
    active = []
    for group in plan['groups']:
        ids = [key for key in group['operations'] if key in pending]
        if ids:
            active.append((group['worker'], ids, sum(cost(k) for k in ids)))
    active.sort(key=lambda item: (-item[2], item[0]))
    active = active[:min(remaining.values())]
    if not active:
        return []
    weights = [load if wave > 1 else 1 for _, _, load in active]
    limits = {k: shares(n - (n*reserve//100 if wave == 1 else 0), weights)
              for k,n in remaining.items()}
    jobs = []
    for i,(worker, ids, _) in enumerate(active):
        job = dict(worker=worker, wave=wave, operations=ids,
                   focus={k:pending[k] for k in ids if pending[k]},
                   limit={k:v[i] for k,v in limits.items()})
        job['token'] = fingerprint([previous, job])
        jobs.append(job)
    return jobs


def budgeted(plan, document, reads, bytes_limit, reserve=20, receipts=()):
    """Replay a private append-only ledger. Never infer an audit result from a receipt."""
    from assessment import fields, strings, text
    require(type(reserve) is int and 0 <= reserve < 100, 'Reserve must be 0..99 percent')
    cap = dict(reads=reads, bytes=bytes_limit)
    require(all(type(n) is int and n-n*reserve//100 >= len(plan['groups']) for n in cap.values()),
            'Give each worker at least one read and one byte after reserve')
    require(plan['flowDigest'] == fingerprint(document), 'Stale operations')
    require(isinstance(receipts, (list, tuple)), 'Expected an ordered receipt array')
    index = {f['id']: f for f in document['flows']}
    pending = dict.fromkeys(index)
    remaining = cap.copy()
    history = []
    wave = 1
    # Include the original budget in the token even when first-round shares coincide.
    session = dict(plan, cap=cap, reserve=reserve)
    previous = fingerprint(session)
    batch = []
    jobs = issue(session, index, pending, remaining, wave, reserve, previous)
    for reply in receipts:
        fields(reply, 'token reads bytes finished pending')
        job = next((j for j in jobs if j['token']==reply['token']), None)
        require(job is not None, 'Stale or duplicate reading receipt')
        for name, limit in job['limit'].items():
            n = reply[name]
            require(type(n) is int and 0 <= n <= limit, 'Usage must fit the issued share')
            remaining[name] -= n
        require(reply['reads'] > 0 or reply['bytes'] == 0, 'Bytes require a read')
        finished = strings(reply['finished'])
        require(finished == reply['finished'], 'Supply exact operation IDs')
        done = set(finished)
        todo = reply['pending']
        require(isinstance(todo, dict) and not done.intersection(todo)
                and done.union(todo)==set(job['operations']), 'Account for each assigned operation once')
        for key in done:
            del pending[key]
        for key, next_check in todo.items():
            pending[key] = text(next_check)
        history.append(dict(job=job, receipt=reply))
        batch.append(reply)
        jobs.remove(job)
        if not jobs:
            # Do not loop on inaccessible material. Keep the exact remaining questions.
            if any(row['reads'] or row['finished'] for row in batch):
                previous = fingerprint([previous, sorted(batch, key=lambda row: row['token'])])
                batch = []
                wave += 1
                jobs = issue(session, index, pending, remaining, wave, reserve, previous)
    status = ('waiting' if jobs else 'returned' if not pending else
              'limited' if not min(remaining.values()) else 'stalled')
    assigned = {name: sum(job['limit'][name] for job in jobs) for name in cap}
    return dict(session, status=status, jobs=jobs, history=history, pending=pending,
                used={k:cap[k]-v for k,v in remaining.items()}, outstanding=assigned,
                available={k:remaining[k]-v for k,v in assigned.items()})
