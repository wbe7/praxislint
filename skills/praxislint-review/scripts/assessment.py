"""Evidence-aware planning and aggregation. No repo execution or network calls."""
from collections import defaultdict
import praxislint as pl

PRECEDENCE = ('FAIL', 'PARTIAL', 'UNKNOWN', 'SKIPPED', 'PASS', 'N/A')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fields(item, required, optional=''):
    require(isinstance(item, dict), 'Expected object')
    req = set(required.split())
    require(req <= item.keys() <= req | set(optional.split()), f'Expected {required} with optional {optional}')


def text(value):
    require(isinstance(value, str) and value.strip(), 'Expected non-empty string')
    return value.strip()


def array(value):
    require(isinstance(value, list), 'Expected a list')
    return value


def strings(value):
    keys = [text(s) for s in array(value)]
    require(len(keys) == len(set(keys)), 'Duplicate list entries')
    return keys


def resolve(facts, known):
    # Scopes add evidence, never silently override a conflicting observation.
    values = defaultdict(set)
    for fact in facts:
        fields(fact, 'key value source')
        key, value = text(fact['key']), fact['value']
        text(fact['source'])
        require(key in known and (value is None or type(value) is bool), 'Invalid fact')
        if value is not None:
            values[key].add(value)
    return ({k: next(iter(v)) if len(v) == 1 else None for k, v in values.items()},
            sorted(k for k, v in values.items() if len(v) > 1))


def obligations(items, allowed):
    """One directly evidenced promise per ID within this object only."""
    result = {}
    for item in array(items):
        fields(item, 'id promise source')
        key = text(item['id'])
        require(key==item['id'] and key in allowed and key not in result,
                'Expected a unique obligation in scope')
        text(item['promise'])
        text(item['source'])
        result[key] = dict(item)
    return result


def match(rule, facts, events, complete, mode, *, include_redundant=False, obligation=None):
    outcome = pl.evaluate(rule, facts, include_redundant=include_redundant)
    triggers = rule['events']
    gated = triggers != '-' and (mode == 'diff' or rule['kind'] != 'product')
    hits = sorted(events.intersection(triggers.split(',')))
    outcome.update(matched=hits, window='not_required' if not gated else 'matched')
    if gated and not hits:
        if complete:
            outcome.update(level='na', ceiling='na', unknown=[], window='excluded')
        else:
            outcome['window'] = 'unknown'
            if outcome['level'] != 'na':
                outcome['level'] = 'unknown'
    if obligation is not None:
        require(obligation['id']==rule['id'], 'Obligation for a different rule')
        # Retain the decision without the local contract, including its
        # reasons for uncertainty. Never infer a missing event or fact.
        base = outcome
        outcome = pl.evaluate(rule, facts, include_redundant=include_redundant, bound=True)
        if base['level']=='na':
            outcome.update(level='na', ceiling='na', unknown=[])
        elif base['level']=='unknown':
            outcome['level']='unknown'
        outcome.update(obligation=obligation, catalogDecision=base,
                       matched=hits, window=base['window'])
    return outcome


def finding_key(row):
    return text(row['cause']), text(row['consequence']), row.get('subgroup', '')


def observations(op, by_id, paths, mode):
    evidence = {}
    for row in array(op.get('observations', [])):
        fields(row, 'id path status source', 'cause consequence fix acceptance priority exception subgroup exclusion comparison nextCheck')
        key, path, status = text(row['id']), text(row['path']), row['status']
        require(key in by_id and path in paths and status in PRECEDENCE, 'Unknown observation target')
        previous = evidence.setdefault((key, path), [])
        text(row['source'])
        level = by_id[key]['level']
        if level in ('unknown', 'na'):
            allowed = ('UNKNOWN','SKIPPED') if level == 'unknown' else ('N/A',)
            require(status in allowed, f'Contradictory scope: {key}')
        if 'exclusion' in row:
            require(status == 'N/A', 'Exclusion requires N/A')
        if status == 'N/A' and level != 'na':
            require('obligation' not in by_id[key],'Split paths outside the obligation')
            text(row.get('exclusion'))
        for field in ('subgroup','exclusion','cause','consequence','fix','acceptance'):
            if field in row:
                text(row[field])
        if 'priority' in row:
            require(row['priority'] in ('P0','P1','P2','P3'), 'Invalid priority')
        require(key == row['id'] and path == row['path'], 'Non-canonical target')
        if 'nextCheck' in row:
            require(status in ('PARTIAL','UNKNOWN'), 'Unexpected nextCheck')
            text(row['nextCheck'])
        if 'comparison' in row:
            require(mode == 'diff' and status == 'FAIL', 'Comparison requires diff and FAIL')
            comparison = row['comparison']
            fields(comparison, 'novelty before change after')
            require(comparison['novelty'] in ('new','existing','unknown'), 'Invalid novelty')
            for field in ('before','change','after'):
                text(comparison[field])
        if status == 'FAIL':
            require(level != 'may', 'Optional practices do not produce violations')
            for k in ('cause','consequence','fix','acceptance'):
                text(row.get(k))
            require(row.get('priority') in ('P0','P1','P2','P3'), 'Missing priority')
        if 'exception' in row:
            from datetime import date
            ex = row['exception']
            fields(ex, 'owner reason compensation review')
            for v in ex.values():
                text(v)
            require(date.fromisoformat(ex['review']).isoformat() == ex['review'],
                    'Expected review date YYYY-MM-DD')
        row = dict(row)
        if 'subgroup' in row:
            row['subgroup'] = text(row['subgroup'])
        if previous:
            # Older reports can contain multiple partial findings on one path.
            # Preserve them only when their individual causes are distinguishable.
            group = [*previous, row]
            require(all(r['status'] in ('FAIL', 'PARTIAL') and 'cause' in r
                        and 'consequence' in r for r in group)
                    and all(finding_key(r) != finding_key(row) for r in previous),
                    'Duplicate or contradictory observation')
        previous.append(row)
    return evidence


def summarize(scope, by_id, evidence, tasks, follow_ups, omitted, only_new):
    component, operation, paths = scope['component'], scope['operation'], scope['paths']
    totals = defaultdict(list)
    for key, item in by_id.items():
        default = 'N/A' if item['level'] == 'na' else 'SKIPPED'
        rows = [row for path in paths for row in evidence.get(
            (key,path), [dict(path=path, status=default)])]
        for row in rows:
            if row['status'] in ('PARTIAL', 'UNKNOWN'):
                follow_ups.append(dict(component=component, operation=operation,
                                       kind=item['kind'], observation=row, path=row['path'], id=key))
            if row['status'] != 'FAIL':
                continue
            novelty = row.get('comparison', {}).get('novelty', 'unknown')
            if only_new and novelty != 'new':
                omitted.append(dict(component=component, operation=operation,
                                    id=key, path=row['path'], novelty=novelty, source=row['source'],
                                    cause=row['cause'], consequence=row['consequence'],
                                    subgroup=row.get('subgroup', '')))
                continue
            group = (component, operation, *finding_key(row))
            task = tasks.setdefault(group, dict(component=component, operation=operation,
                                    cause=group[2], consequence=group[3], subgroup=group[4], priority=row['priority'],
                                    ids=[], evidence=[], fixes=[], acceptance=[]))
            task['priority'] = min(row['priority'], task['priority'])
            for field, value in [('ids',key), ('fixes',row['fix']), ('acceptance',row['acceptance'])]:
                if value not in task[field]:
                    task[field].append(value)
            proof = {**row, 'kind':item['kind'], 'adopted':item['adopted'], 'level':item['level']}
            if 'obligation' in item:
                proof['obligation'] = item['obligation']
            task['evidence'].append(proof)
        status = min((r['status'] for r in rows), key=PRECEDENCE.index)
        totals[status].append(key)
        if status not in ('SKIPPED','N/A') or any('source' in row for row in rows):
            item['paths'] = rows
        item['status'] = status
    return dict(totals)


def run(data, assess=False):
    fields(data, 'mode revision window operations', 'base facts adopted kinds digest onlyNew')
    mode = data['mode']
    require(mode in ('diff','audit'), 'Expected diff or audit')
    only_new = data.get('onlyNew', False)
    require(type(only_new) is bool and (not only_new or mode == 'diff'), 'onlyNew requires diff')
    follow_ups, omitted = [], []
    if mode == 'diff' or 'base' in data:
        text(data.get('base'))
    facts, _, rules, _ = pl.load()
    fingerprint = pl.digest()
    require(data.get('digest', fingerprint) == fingerprint, 'Catalog mismatch')
    kinds = strings(data.get('kinds', ['product','change']))
    require(kinds and set(kinds) <= set(pl.KINDS), 'Invalid kinds')
    adopted = strings(data.get('adopted', []))
    require(set(adopted) <= {r['id'] for r in rules}, 'Invalid policy IDs')
    common = array(data.get('facts', []))
    operations, tasks, seen = [], {}, set()
    for op in array(data['operations']):
        fields(op, 'component operation paths', 'facts events complete eventSource observations obligations')
        component, operation = text(op['component']), text(op['operation'])
        require((component,operation) not in seen, 'Duplicate operation')
        seen.add((component,operation))
        paths = strings(op['paths'])
        require(paths, 'Declare a sample')
        selected = pl.expand_events(strings(op.get('events', [])))
        complete = op.get('complete', False)
        require(type(complete) is bool, 'complete must be boolean')
        if selected or complete or 'eventSource' in op:
            text(op.get('eventSource'))
        selected_facts = common + array(op.get('facts', []))
        values, conflicts = resolve(selected_facts, facts)
        commitments = obligations(op.get('obligations', []), {r['id'] for r in rules if r['kind'] in kinds})
        by_id = {}
        for rule in rules:
            if rule['kind'] not in kinds:
                continue
            item = match(rule,values,selected,complete,mode,obligation=commitments.get(rule['id']))
            item.update(kind=rule['kind'], adopted=rule['id'] in adopted)
            by_id[rule['id']] = item
        scope = dict(component=component, operation=operation, paths=paths, events=sorted(selected),
                     complete=complete, eventSource=op.get('eventSource'), facts=selected_facts,
                     conflicts=conflicts)
        if assess:
            evidence = observations(op, by_id, paths, mode)
            scope['coverage'] = summarize(scope, by_id, evidence, tasks, follow_ups, omitted, only_new)
            scope['coverageByKind'] = {kind: {} for kind in kinds}
            for key, item in by_id.items():
                group = scope['coverageByKind'][item['kind']]
                group.setdefault(item['status'], []).append(key)
        else:
            require('observations' not in op, 'Use report for observations')
        scope['selected'] = {k:v for k,v in by_id.items() if v['level'] not in ('na','unknown')}
        scope['uncertain'] = {k:v for k,v in by_id.items() if v['level']=='unknown'}
        scope['excluded'] = {k:v for k,v in by_id.items() if v['level']=='na'}
        operations.append(scope)
    require(operations, 'No operations')
    for task in tasks.values():
        task['adoptedIDs'] = [k for k in task['ids'] if k in adopted]
        task['proposalIDs'] = [k for k in task['ids'] if k not in adopted]
    return dict(version=pl.VERSION, digest=fingerprint, revision=text(data['revision']),
                base=data.get('base'), mode=mode, window=text(data['window']), kinds=kinds,
                onlyNew=only_new, followUps=follow_ups, omitted=omitted,
                operations=operations, tasks=sorted(tasks.values(), key=lambda t:t['priority']))
