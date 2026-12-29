"""Object-level coverage of the agreed Exhaustive map, independent of job counts."""
from collections import Counter, defaultdict
from copy import deepcopy

import audit
import depth
import evidence
import praxislint as pl
from assessment import PRECEDENCE, array, fields, match, obligations, require, strings, text
from discovery import fingerprint


def targets(plan):
    """Scopes are ordered in the catalog. The first is the default unit."""
    names = plan.get('targets', {})
    require(isinstance(names, dict) and names.keys() <= set(pl.SCOPES) - {'operation'},
            'Expected scope names in targets. Operations come from the map')
    for scope, items in names.items():
        require(strings(items) == items and items, 'Expected unique non-empty target names')
    for scope in pl.SCOPES:
        if scope == 'operation':
            continue
        if scope == 'component':
            items = [text(op['component']) for op in plan['audit']['operations']]
            items.extend(names.get(scope, []))
        else:
            items = names.get(scope, [scope])
        for name in dict.fromkeys(items):
            yield scope, name


def subjects(plan, rules, facts):
    by_scope = defaultdict(list)
    for rule in rules:
        by_scope[rule['scopes'][0]].append(rule)
    for scope, name in targets(plan):
        yield dict(scope=scope, target=name, paths=[]), by_scope[scope], {}
    for path, ref in audit.mapped_paths(plan).items():
        values, conflicts, events, complete = audit.inherited(ref, facts)
        promises = obligations(ref.get('context', {}).get('obligations', []),
                               {r['id'] for r in rules if 'operation' in r['scopes']})
        # Also carry direct obligations and applicable alternate scales, including
        # changes triggered on this path. A window elsewhere cannot resolve them.
        selected = []
        levels = {}
        for rule in rules:
            if 'operation' not in rule['scopes']:
                continue
            key = rule['id']
            info = match(rule, values, events, complete, 'audit', obligation=promises.get(key))
            if (rule['scopes'][0] == 'operation' or key in promises or
                    info['level'] in ('must', 'should') or info['matched'] and rule['kind']=='change'):
                selected.append(rule)
                levels[key] = info
        obj = dict(scope='operation', component=ref['component'], target=ref['operation'],
                   paths=[path], conflicts=conflicts)
        yield obj, selected, levels


def required_objects(plan, catalog, facts, profiles):
    """Add declared pairs, including empty checks and subjects outside the initial map."""
    extra = {}
    for (scope, target, paths), levels in profiles:
        for key, info in levels.items():
            if 'obligation' not in info:
                continue
            ident = audit.subject_key(scope, target, paths[0] if paths else None)
            if ident not in extra:
                extra[ident] = (dict(scope=scope, target=target, paths=list(paths)), {})
            _, selected = extra[ident]
            # Coverage is by path. Inheritance in an assignment also needs
            # the specific name under which this promise was declared.
            prior = selected.setdefault(key, dict(info, obligationTarget=target))
            if prior['level'] != info['level']:
                prior['level'] = 'unknown'
            if prior['window'] != info['window']:
                prior.update(window='unknown', matched=[])
            elif prior['matched'] != info['matched'] and prior['window'] != 'unknown':
                prior['matched'] = sorted(set(prior['matched']).union(info['matched']))
    for obj, rules, levels in subjects(plan, catalog, facts):
        ident = audit.subject_key(obj['scope'], obj['target'], next(iter(obj['paths']), None))
        selected = {r['id']: levels.get(r['id'], {}) for r in rules}
        if ident in extra:
            selected.update(extra.pop(ident)[1])
        yield ident, obj, selected
    for ident, (obj, selected) in extra.items():
        yield ident, obj, selected


def ledger(state, rows=(), profiles=(), *, window_disputes=(), profile_disputes=()):
    facts, _, catalog, _ = pl.load()
    evidence = defaultdict(list)
    for row in rows:
        for path in row['paths'] or [None]:
            key = audit.subject_key(row['scope'], row['target'], path)
            evidence[key, row['id']].append(row)
    counts = Counter()
    kinds = {k: Counter() for k in pl.KINDS}
    objects = []
    kind = {r['id']: r['kind'] for r in catalog}
    for ident, obj, levels in required_objects(state['plan'], catalog, facts, profiles):
        checks = {}
        for key, info in levels.items():
            seen = evidence.get((ident, key), ())
            if 'obligation' in info:
                # A suspended observation remains in checks, but did not
                # examine this promise, even when the rule ID matches.
                seen = [r for r in seen if r.get('obligation') == info['obligation']]
            status = min((r['status'] for r in seen), key=PRECEDENCE.index, default='SKIPPED')
            level = info.get('level', 'unknown')
            if seen:
                reported = {r['level'] for r in seen}
                level = next(iter(reported)) if len(reported) == 1 else 'unknown'
            cell = dict(level=level, status=status, refs=[r['key'] for r in seen])
            if info:
                cell.update(window=info['window'], matched=info['matched'])
                if 'obligation' in info:
                    # Use the same checks as the result. A map with an open
                    # event window does not override a checked path's window.
                    windows = [r.get('catalogDecision', {}) for r in seen]
                    if windows and all('window' in w and 'matched' in w for w in windows):
                        if len({w['window'] for w in windows}) == 1:
                            cell.update(window=windows[0]['window'],
                                        matched=sorted({e for w in windows for e in w['matched']}))
                        else:
                            cell.update(window='unknown', matched=[])
                    cell['obligation'] = info['obligation']
                    if info.get('obligationTarget', obj['target']) != obj['target']:
                        cell['obligationTarget'] = info['obligationTarget']
            if (ident, key) in window_disputes:
                cell.update(level='unknown', window='unknown', matched=[])
            if (ident, key) in profile_disputes:
                cell.update(level='unknown')
            checks[key] = cell
            counts[status] += 1
            kinds[kind[key]][status] += 1
        objects.append(dict(obj, checks=checks))
    return dict(objects=objects, counts=dict(counts), byKind=kinds, total=sum(counts.values()),
                open=counts['SKIPPED'], uncertain=counts['UNKNOWN'] + counts['PARTIAL'])


def outstanding(ledger):
    for obj in ledger['objects']:
        for key, cell in obj['checks'].items():
            if cell['status'] == 'SKIPPED':
                gap = dict(scope=obj['scope'], target=cell.get('obligationTarget', obj['target']),
                           paths=obj['paths'], id=key, level=cell['level'])
                if 'obligation' in cell:
                    gap['obligation'] = cell['obligation']
                yield gap


MANDATE = 'id source target command'
MANDATE_FIELDS = {
    'UNSTARTED': '', 'SKIPPED': 'result', 'N/A': 'result',
    'UNKNOWN': 'result goals stop static external', 'CHECKED': 'result goals stop static',
}


def mandate_rows(items, previous=(), origin=None, bounds=None):
    """One requirement per object. The coordinator owns the substantive conclusions."""
    prior = {row['id']: row for row in previous}
    result, seen = {}, set()
    for item in array(items):
        require(isinstance(item, dict), 'Expected a mandatory check')
        status = item.get('status', 'UNSTARTED')
        require(isinstance(status, str) and status in MANDATE_FIELDS, 'Invalid mandate status')
        fields(item, MANDATE + ' ' + MANDATE_FIELDS[status], 'origin status goals')
        goals = strings(item['goals']) if 'goals' in item else []
        if 'goals' in item:
            require(goals, 'List the goals of the required check')
        ref = tuple(text(item[k]) for k in MANDATE.split())
        key, _, _, command = ref
        require(key not in result and ref[1:] not in seen and key == item['id'],
                'Duplicate or invalid mandate')
        seen.add(ref[1:])
        depth.location(item['source'], bounds)
        old = prior.pop(key, None)
        if old:
            require(all(old[k] == item[k] for k in MANDATE.split()),
                    'Keep mandate identity. Record a new requirement separately')
            require(status != 'UNSTARTED' or old['status'] == 'UNSTARTED',
                    'A previously recorded result cannot be unstarted')
            require(set(strings(old.get('goals', []))) <= set(goals),
                    'Keep all registered goals, including skipped or inapplicable conditions')
        found = old['origin'] if old else origin or item.get('origin')
        require(found in ('initial', 'late') and item.get('origin', found) == found,
                'Invalid mandate origin')
        row = dict(deepcopy(item), origin=found, status=status)
        if status != 'UNSTARTED':
            text(row['result'])
        if status in ('UNKNOWN', 'CHECKED'):
            text(row['stop'])
            require(text(row['static']) != command, 'Explain what the command covers')
        if status == 'UNKNOWN':
            text(row['external'])
        result[key] = row
    require(not prior, 'Include every previously registered mandate')
    return list(result.values())


def set_mandates(state, document, seal=None):
    """Attach a baseline or reconcile all known requirements at an exact checkpoint."""
    if document is None:
        kinds = {'documentation', 'instructions', 'ci', 'process'}
        sources = (state['sources'] or {}).get('sources', [])
        if state['mode'] != 'quick' and (any(s['kind'] in kinds for s in sources) or
                any(kinds & evidence.path_kinds(p) for p in state.get('depthPlan', {}).get('bounds', {}))):
            state['mandates'] = dict(items=[])
        return
    require(state['mode'] != 'quick', 'Quick covers the diff and its direct effects only')
    fields(document, 'revision items' if seal is None else 'revision items seal',
           '' if seal is None else 'review')
    require(document['revision'] == state['plan']['audit']['revision'], 'Wrong mandate revision')
    if seal is not None:
        require(document['seal'] == seal, 'Stale mandate review')
    rows = mandate_rows(document['items'], state.get('mandates', {}).get('items', []),
                        'initial' if seal is None else 'late', state.get('depthPlan', {}).get('bounds'))
    state['mandates'] = dict(items=rows)
    if 'review' in document:
        state['mandates'].update(review=text(document['review']), reviewedAt=review_point(state))


def review_point(state):
    # History is append-only. A later answer, scenario map or reconciliation needs a fresh review.
    return fingerprint([len(state['history']), state.get('flows'), state.get('guarantees')])


def mandate_summary(rows, review):
    counts = Counter(r['status'] for r in rows)
    return dict(items=rows, counts=dict(counts), review=review, reviewed=review is not None,
                open=counts['UNSTARTED'] + counts['SKIPPED'], uncertain=counts['UNKNOWN'])


def mandate_coverage(state):
    sheet = state['mandates']
    review = sheet.get('review') if sheet.get('reviewedAt') == review_point(state) else None
    return mandate_summary(sheet['items'], review)


def validate_mandates(report):
    if 'mandates' not in report:
        return
    sheet = report['mandates']
    fields(sheet, 'items counts review reviewed open uncertain')
    rows = mandate_rows(sheet['items'])
    review = None if sheet['review'] is None else text(sheet['review'])
    require(fingerprint(sheet) == fingerprint(mandate_summary(rows, review)), 'Invalid mandate totals')
    if sheet['open'] or not sheet['reviewed']:
        require(report['completion'] in ('PAUSED', 'INCOMPLETE'), 'Outstanding mandatory checks')
    if sheet['uncertain']:
        require(report['completion'] != 'COMPLETE', 'Missing external evidence')


def solo(state, packet):
    """Expand shared evidence only for explicitly listed checks in the current wave."""
    fields(packet, 'replies', 'unavailable')
    jobs = {job['token']: job for job in state['jobs']}
    replies = []
    for raw in array(packet['replies']):
        reply = deepcopy(raw)
        require(isinstance(reply, dict), 'Expected reply')
        job = jobs.pop(text(reply.get('token')), None)
        require(job is not None and job['role'] != 'verify' and job['intent'] != 'independent',
                'Expected one own search job per token. Use --reply for independent answers')
        for subject in array(reply.get('subjects', [])):
            require(isinstance(subject, dict), 'Expected subject')
            expanded = []
            for row in array(subject.get('checks')):
                require(isinstance(row, dict), 'Expected check')
                if 'ids' not in row:
                    expanded.append(row)
                    continue
                fields(row, 'ids status source shared', 'nextCheck')
                ids = strings(row.pop('ids'))
                require(ids and row['status'] in ('PASS', 'UNKNOWN', 'PARTIAL', 'N/A'),
                        'List explicit checks. Keep violations separate')
                text(row['source'])
                row['source'] += ' · ' + text(row.pop('shared'))
                expanded.extend(dict(row, id=key) for key in ids)
            subject['checks'] = expanded
        replies.append(reply)
    if 'unavailable' in packet:
        reason = text(packet['unavailable'])
        replies.extend(dict(token=token, unavailable=reason) for token, job in jobs.items()
                       if job['role'] == 'verify' or job['intent'] == 'independent')
    require(replies, 'No matching solo replies')
    return replies
