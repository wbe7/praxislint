"""Account for every discovered entry and every path × rule without claiming completeness."""
from collections import Counter, defaultdict
import re

from assessment import PRECEDENCE, array, fields, require, run, strings, text
from discovery import fingerprint
import praxislint as pl

RISKS = ('high','unknown','medium','low')
OPEN = ('SKIPPED','PARTIAL','UNKNOWN')


def inventory_ids(data):
    inv = data['inventory']
    fields(inv, 'revision entries stats')
    require(fingerprint(inv) == data['inventoryDigest'], 'Inventory changed')
    require(text(inv['revision']) == data['audit']['revision'], 'Snapshot mismatch')
    require(isinstance(inv['stats'],dict) and all(type(v) is int and v >= 0
            for v in inv['stats'].values()), 'Invalid inventory counts')
    ids = set()
    for n, item in enumerate(array(inv['entries']),1):
        fields(item,'id surface label source','routeScope')
        if 'routeScope' in item:
            require(item['surface']=='http' and item['routeScope']=='relative-prefix-unverified',
                    'Invalid route scope')
        require(item['id'] == f'E{n}', 'Unexpected entry ID')
        for v in item.values():
            text(v)
        ids.add(item['id'])
    return ids


def matrix(scope):
    # A FAIL on one path must never mask a skipped path in the remaining work.
    cells = {path:defaultdict(list) for path in scope['paths']}
    by_kind = defaultdict(Counter)
    partial = set()
    for bucket in ('selected','uncertain','excluded'):
        for key, item in scope[bucket].items():
            statuses = defaultdict(set)
            for row in item.get('paths', []):
                statuses[row['path']].add(row['status'])
            for path, groups in cells.items():
                states = statuses.get(path, {item['status']})
                # Multiple legacy rows may show both a known defect and open evidence.
                if 'PARTIAL' in states:
                    partial.add(path)
                status = min(states,key=PRECEDENCE.index)
                groups[status].append(key)
                by_kind[item['kind']][status] += 1
    return cells, by_kind, partial


def merge_partitions(tasks, operations):
    # A difference in applicability splits profiles, not a shared defect.
    parents = {(op['component'],op['operation']):op['parentOperation']
               for op in operations if 'parentOperation' in op}
    merged = {}
    for task in tasks:
        component, name = task['component'], task['operation']
        parent = parents.get((component,name),name)
        key = (component,parent,task['cause'],task['consequence'],task['subgroup'])
        if key not in merged:
            merged[key] = dict(task,operation=parent)
            continue
        target = merged[key]
        target['priority'] = min(target['priority'],task['priority'])
        target['evidence'].extend(task['evidence'])
        for field in ('ids','adoptedIDs','proposalIDs','fixes','acceptance'):
            for value in task[field]:
                if value not in target[field]:
                    target[field].append(value)
    return list(merged.values())


def coverage(data):
    fields(data, 'inventory inventoryDigest audit', 'excluded budget targets')
    request = data['audit']
    fields(request,'mode revision window kinds operations','facts adopted digest')
    require(request['mode']=='audit' and set(strings(request['kinds']))==set(pl.KINDS),
            'Deep coverage requires audit and all four kinds')
    budget = data.get('budget',5)
    require(type(budget) is int and 0 <= budget <= 8, 'Expected budget 0..8')
    remaining = inventory_ids(data)

    def claim(entries):
        keys = strings(entries)
        require(set(keys) <= remaining, 'Unknown or already claimed entry')
        remaining.difference_update(keys)
        return keys

    exclusions = array(data.get('excluded',[]))
    for item in exclusions:
        fields(item,'entries reason source')
        text(item['reason'])
        text(item['source'])
        require(claim(item['entries']), 'Empty exclusion')

    meta, operations = [], []
    for unit in array(request['operations']):
        fields(unit,'component operation entries paths',
               'source effect risk reason facts events complete eventSource observations parentOperation obligations')
        entries = claim(unit['entries'])
        require(entries == unit['entries'], 'Non-canonical entry IDs')
        paths = strings(unit['paths'])
        require(paths == unit['paths'], 'Non-canonical path IDs')
        require({p for p in paths if re.fullmatch(r'E[0-9]+',p)} == set(entries),
                'Keep every entry as a separate path')
        info = {k:unit[k] for k in ('entries','source','effect','risk','reason') if k in unit}
        confirmed = 'source' in info
        if confirmed:
            for k in ('source','effect','reason'):
                text(info.get(k))
            require(info.get('risk') in RISKS,'Expected high, medium, low or unknown')
        else:
            require(entries and len(info)==1 and 'observations' not in unit,
                    'Confirm the operation before recording evidence')
        if 'parentOperation' in unit:
            info['parentOperation'] = text(unit['parentOperation'])
            require(text(unit['operation']).startswith(info['parentOperation']+' ['),
                    'Invalid partition name')
        meta.append(dict(info, confirmed=confirmed))
        operations.append({k:v for k,v in unit.items() if k not in info})
    # A project with no signals remains an explicit discovery gap.
    require(operations, 'No operations. Add a sourced operation from the contract')
    report = run(dict(request,operations=operations), True)
    counts, backlog, results = defaultdict(Counter), [], []
    for scope, info, unit in zip(report['operations'],meta,operations):
        cells, by_kind, partial = matrix(scope)
        for kind, total in by_kind.items():
            counts[kind].update(total)
        open_paths = [path for path, g in cells.items() if path in partial or any(k in g for k in OPEN)]
        started = any(set(g)-{'N/A','SKIPPED'} for g in cells.values())
        if not info['confirmed']:
            state = 'candidate'
        elif not started and open_paths:
            state = 'pending'
        elif open_paths:
            state = 'incomplete'
        else:
            state = 'assessed'
        name = dict(component=scope['component'],operation=scope['operation'])
        rules = {key:{k:v for k,v in item.items() if k not in ('paths','status')}
                 for bucket in ('selected','uncertain','excluded')
                 for key,item in scope[bucket].items()}
        results.append(dict(name, **info, state=state, matrix=cells, rules=rules,
                            facts=scope['facts'], conflicts=scope['conflicts'], coverageByKind=by_kind,
                            observations=unit.get('observations',[]), events=scope['events'],
                            eventSource=scope['eventSource'], complete=scope['complete']))
        if state != 'assessed':
            backlog.append(dict(name, risk=info.get('risk','unknown'),state=state,
                                paths=open_paths,reason=info.get('reason','Confirm entry and impact')))
    # Tie-break within a risk tier by taking one operation per component first.
    backlog.sort(key=lambda item:(item['state']=='incomplete',item['component'],item['operation']))
    started = Counter(row['component'] for row in results
                      if row['state'] in ('incomplete','assessed'))
    rounds = Counter()
    ranked = []
    for item in backlog:
        key = (item['risk'], item['component'])
        rank = (RISKS.index(item['risk']), started[item['component']] + rounds[key])
        ranked.append((rank, item))
        rounds[key] += 1
    backlog = [item for _,item in sorted(ranked, key=lambda pair: pair[0])]
    return dict(adopted=strings(request.get('adopted',[])), version=report['version'],
                revision=report['revision'], window=report['window'], digest=report['digest'],
                inventoryDigest=data['inventoryDigest'], scan=data['inventory']['stats'],
                unassigned=sorted(remaining,key=lambda k:int(k[1:])), excluded=exclusions,
                operations=results, states=Counter(o['state'] for o in results),
                coverageByKind=counts, nextBatch=backlog[:budget], deferred=backlog[budget:],
                tasks=merge_partitions(report['tasks'],results), followUps=report['followUps'])


def render(data):
    """Self-contained, inert view. Never interpolate project data as markup."""
    return render_coverage(data,coverage(data))


def render_coverage(data,result):
    from html import escape as e
    labels = {'candidate':'Кандидат','pending':'В очереди','incomplete':'Начата','assessed':'Проверена'}
    lookup = {r['id']:r for r in data['inventory']['entries']}
    title = 'Карта операций'
    parts = ['<!doctype html><html lang="ru"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;'
             ' ; style-src &apos;unsafe-inline&apos;"><title>'+title+'</title>',
             """<style>body{font:16px/1.5 system-ui;color:#19364a;background:#f2f6fa;
             margin:32px auto;padding:0 4%;max-width:1040px;overflow-wrap:anywhere}
             h1,h2{line-height:1.2}small{color:#465d70}summary{cursor:pointer;font-weight:650}
             details,article{margin:10px 0;background:white;border-radius:9px;padding:15px}
             details details{border:1px solid #dfe8ef}b{color:#00665e}
             .metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:10px}
             .metrics article{margin:0;border-top:3px solid #05786b}
             .metrics b{font-size:1.55rem;display:block}a{color:#005d63}
             .FAIL{color:#a32829}.UNKNOWN,.PARTIAL{color:#955200}</style>""",
             pl.logo(), '<br><b>'+e(result['revision'])+'</b><h1>'+title+'</h1>',
             f"<p>Входов {len(lookup)} · операций {len(result['operations'])} · "
             f"без назначения {len(result['unassigned'])} · задач {len(result['tasks'])}</p>",
             '<small>Охват ограничен снимком и профилем. Обнаружение входа не означает проверку.</small>',
             '<p>Принятые ID · '+e(', '.join(result['adopted']) or 'не указаны')+'</p>',
             '<small>Остальные отклонения — предложения пилота.</small>',
             '<p>Сканирование · '+e(str(result['scan']))+'</p><h2>Следующая очередь</h2>']
    for item in result['nextBatch']:
        parts.append('<article><b>'+e(item['risk'])+'</b> · '+e(item['component'])+' / '+
                     e(item['operation'])+' — '+e(item['reason'] if item['state']!='candidate'
                                                 else 'Подтвердить вход и последствия')+'</article>')
    parts.append(f"<p>Отложено операций · {len(result['deferred'])}</p>")
    def entry(key):
        row = lookup.get(key)
        hint = ' · относительный путь, проверьте префикс' if row and row.get('routeScope') else ''
        return e(key + (' · '+row['label']+hint+' · '+row['source'] if row else ''))
    for key in result['unassigned']:
        parts.append('<p>Без назначения · '+entry(key)+'</p>')
    for exc in result['excluded']:
        parts.append('<p>Исключено · '+', '.join(map(entry, exc['entries']))+' · '+
                     e(exc['reason'])+' · '+e(exc['source'])+'</p>')
    parts.append('<h2 id="matrix">Операции и пути</h2>')
    for op in result['operations']:
        parts.append('<details><summary>'+e(op['component'])+' / '+e(op['operation'])+' · '+
                     labels[op['state']]+' · '+str(len(op['matrix']))+'</summary>')
        if op['confirmed']:
            parts.append('<p>'+e(' · '.join(op[k] for k in ('risk','reason','effect','source')))+'</p>')
        for key, item in op['rules'].items():
            if 'obligation' in item:
                obj = item['obligation']
                parts.append('<p>Обязательство · '+e(' · '.join((key,obj['promise'],obj['source'])))+'</p>')
        for path, groups in op['matrix'].items():
            parts.append('<details><summary>'+entry(path)+'</summary>')
            for status in PRECEDENCE:
                if status in groups:
                    parts.append(f'<p><b class="{status}">{status} · {len(groups[status])}</b> '+
                                 e(' '.join(groups[status]))+'</p>')
            for row in op['observations']:
                if row['path']==path:
                    rule = op['rules'][row['id']]
                    levels = rule['level'].upper()+' → '+rule['ceiling'].upper()
                    policy = 'принято' if rule['adopted'] else 'пилот'
                    parts.append('<p>'+e(' · '.join([row['id'],levels,policy,row['status'],row['source'],
                                                     row.get('nextCheck','')]))+'</p>')
            parts.append('</details>')
        parts.append('</details>')
    parts.append('<h2 id="tasks">Задачи</h2>')
    for task in result['tasks']:
        parts.append('<article><b>'+e(' · '.join(task[k] for k in ('priority','component','operation')))+
                     '</b><p>Принято · '+e(', '.join(task['adoptedIDs']) or '—')+
                     '　Пилот · '+e(', '.join(task['proposalIDs']) or '—')+'</p><p>'+e(task['cause']+' → '+task['consequence'])+'</p><p>'+
                     e(' '.join(task['fixes']))+'</p>Приёмка · '+e(' '.join(task['acceptance']))+
                     '<p>Пути · '+e(', '.join(dict.fromkeys(row['path'] for row in task['evidence'])))+
                     '</p><small>'+e(' · '.join(dict.fromkeys(row['source'] for row in task['evidence'])))+
                     '</small></article>')
    parts.append('<small>Каталог · '+e(result['digest'])+'</small></html>')
    return '\n'.join(parts)
