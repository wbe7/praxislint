"""Bounded, resumable assignment of static reviews. The host launches agents."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from secrets import token_hex

from assessment import array, fields, require, strings, text
from deep_audit import RISKS, coverage
from discovery import fingerprint
import praxislint as pl

FORMAT = 'praxislint-wave-1'
HIGH = ('P0','P1')


def configure(parser):
    parser.add_argument('--limit',type=int)
    parser.add_argument('--width',type=int)
    parser.add_argument('--reply',action='append',type=Path,default=[])
    output=parser.add_mutually_exclusive_group()
    output.add_argument('--export',action='store_true')
    output.add_argument('--html',action='store_true')


def index(plan):
    entries = {e['id']:e for e in plan['inventory']['entries']}
    paths = {}
    for n,op in enumerate(plan['audit']['operations'],1):
        for j,path in enumerate(op['paths'],1):
            key = path if path in entries else f'U{n}P{j}'
            paths[key] = dict(key=key,unit=n,component=op['component'],operation=op['operation'],
                              path=path,risk=op.get('risk','unknown'))
            context = {k:op[k] for k in ('source','effect','reason','facts','events','eventSource','complete','obligations')
                       if k in op}
            if context:
                paths[key]['context'] = context
            if path in entries:
                paths[key].update(entries[path])
            else:
                paths[key]['source'] = op.get('source','')
    return paths


def pack(paths, attempts, slots):
    """Balance whole operations. Prefer untouched groups, then high risk and size."""
    units = defaultdict(list)
    for p in paths:
        units[p['unit']].append(p)
    def rank(group):
        return (min(attempts.get(p['key'],0) for p in group),
                RISKS.index(group[0]['risk']), -len(group), group[0]['unit'])
    bins = [[] for _ in range(min(slots,len(units)))]
    for group in sorted(units.values(),key=rank):
        min(bins,key=len).extend(group)
    return bins


def records(state):
    for item in state['history']:
        for n, row in enumerate(item['reply'].get('checks',[]),1):
            yield f"F{item['job']['number']}.{n}", row


def findings(state):
    bound={path:{obj['id'] for obj in record.get('context',{}).get('obligations',[])}
           for path,record in index(state['plan']).items()}
    return {key:row for key,row in records(state) if row.get('priority') in HIGH or
            (row['status']=='FAIL' and any(row['id'] in bound[p] for p in row['paths']))}


def verified_rows(state, paths, provisional):
    """Hold a task as a whole, including lower priority rows for its cause."""
    verdicts = {r['key']:r for item in state['history'] for r in item['reply'].get('verdicts',[])}
    held = {}
    def group(key,row):
        op = state['plan']['audit']['operations'][paths[key]['unit']-1]
        return (text(op['component']), text(op.get('parentOperation',op['operation'])),
                text(row['cause']), text(row['consequence']))
    if not provisional:
        for claim, row in findings(state).items():
            verdict = verdicts.get(claim,{})
            if verdict.get('decision')!='confirmed':
                for key in row['paths']:
                    held[group(key,row)] = verdict.get('source','Нужна независимая перепроверка')
    for _,row in records(state):
        for key in row['paths']:
            observation = {k:v for k,v in row.items() if k not in ('paths','effect','risk','facts')}
            if row['status']=='FAIL' and group(key,row) in held:
                observation = dict(id=row['id'],status='UNKNOWN',source=row['source'],
                                   nextCheck=held[group(key,row)])
            yield key,row,observation


def validate_review(job,reply):
    fields(reply,'token checks')
    keys = {p['key'] for p in job['paths']}
    for check in array(reply['checks']):
        fields(check,'paths effect risk facts id status source',
               'priority cause consequence fix acceptance nextCheck')
        paths = strings(check['paths'])
        require(paths and paths == check['paths'] and set(paths)<=keys,'Outside assignment')
        require(check['risk'] in RISKS,'Invalid impact')
        text(check['effect'])
        text(check['source'])
        text(check['id'])
        require(check['status'] in ('PASS','FAIL','PARTIAL','UNKNOWN'),'Invalid status')
        require(strings(check['facts'])==check['facts'],'Invalid fact keys')
        if check['status']=='FAIL':
            for key in ('priority','cause','consequence','fix','acceptance'):
                text(check.get(key))
        else:
            require(not set(check).intersection(('priority','cause','consequence','fix','acceptance')),
                    'Only FAIL carries a proposed fix')
        if check['status'] in ('PARTIAL','UNKNOWN'):
            text(check.get('nextCheck'))


def accept(state,reply):
    require(isinstance(reply,dict),'Expected reply object')
    job = next((j for j in state['jobs'] if j['token']==reply.get('token')),None)
    require(job is not None,'Unknown, stale or already consumed token')
    if 'unavailable' in reply:
        fields(reply,'token unavailable')
        text(reply['unavailable'])
    elif job['role']=='review':
        validate_review(job,reply)
    else:
        fields(reply,'token verdicts')
        remaining = {item['key'] for item in job['claims']}
        for row in array(reply['verdicts']):
            fields(row,'key decision source')
            require(text(row['key']) in remaining and row['key']==row['key'].strip(),
                    'Unexpected verification key')
            require(row['decision'] in ('confirmed','disputed','unknown'),'Invalid verdict')
            text(row['source'])
            remaining.remove(row['key'])
        require(not remaining,'Incomplete verification')
    state['jobs'].remove(job)
    state['history'].append(dict(job=job,reply=reply))
    state['history'].sort(key=lambda r:r['job']['number'])


def materialize(state,provisional=False):
    """Split differing evidence scopes. Keep mutually unrelated facts isolated."""
    plan = deepcopy(state['plan'])
    paths = index(plan)
    checks = defaultdict(list)
    for key,check,observation in verified_rows(state,paths,provisional):
        p = paths[key]
        checks[p['unit'],p['path']].append((check,observation))
    updated = []
    reserved = {(text(op['component']),text(op['operation'])) for op in plan['audit']['operations']}
    for i,op in enumerate(plan['audit']['operations'],1):
        # Identical check sets can share an operation without broadening applicability.
        groups = defaultdict(list)
        for path in op['paths']:
            groups[fingerprint(checks[i,path])].append(path)
        for members in groups.values():
            rows = checks[i,members[0]]
            unit = dict(op,paths=members,entries=[p for p in members if p in op['entries']])
            if len(groups)>1:
                unit['parentOperation'] = op.get('parentOperation',op['operation'])
                # A handwritten operation may already have the generated label.
                component, parent = text(op['component']), text(op['operation'])
                label = parent+' ['+members[0]+']'
                while (component,label) in reserved:
                    label += ' [split]'
                reserved.add((component,label))
                unit['operation'] = label
            if rows and 'source' not in op:
                unit.update(source=rows[0][0]['source'],reason=rows[0][0]['effect'],
                            risk=min((r['risk'] for r,_ in rows),key=RISKS.index),
                            effect=' / '.join(dict.fromkeys(r['effect'] for r,_ in rows)))
            if rows:
                unit['facts'] = list(op.get('facts',[])) + [
                    dict(key=k,value=True,source=r['source']) for r,_ in rows for k in r['facts']]
                unit['observations'] = []
                for path in members:
                    # A disputed cause may coexist with a separate confirmed FAIL
                    # for the same property. Keep the verdicts in the session.
                    resolved = {obs['id'] for _,obs in rows if obs['status']=='FAIL'}
                    seen_unknown = set()
                    for _,obs in rows:
                        if not provisional and obs['status']=='UNKNOWN':
                            if obs['id'] in resolved or obs['id'] in seen_unknown:
                                continue
                            seen_unknown.add(obs['id'])
                        unit['observations'].append(dict(obs,path=path))
            updated.append(unit)
    plan['audit']['operations'] = updated
    return plan


def issue(state,role,**payload):
    number = len(state['history'])+len(state['jobs'])+1
    require(state['limit'] is None or number<=state['limit'],'Budget exhausted')
    job = dict(role=role,number=number,round=state['round'],
               revision=state['plan']['audit']['revision'],digest=state['digest'],**payload)
    job['token'] = fingerprint([state['session'],job])[:24]
    state['jobs'].append(job)


def advance(state):
    paths = index(state['plan'])
    attempted = defaultdict(int)
    seen,decided = set(),set()
    for item in state['history']:
        for p in item['job'].get('paths',[]):
            attempted[p['key']] += 1
    for key,_,observation in verified_rows(state,paths,False):
        seen.add(key)
        if observation['status'] in ('FAIL','PASS'):
            decided.add(key)
    todo = [v for k,v in paths.items() if k not in seen]
    claims = findings(state)
    verdicts = {r['key']:r for item in state['history'] for r in item['reply'].get('verdicts',[])}
    state['progress'] = dict(paths=len(paths),started=len(seen),decided=len(decided),
                             untouched=[p['key'] for p in todo],
                             held=[k for k in claims if verdicts.get(k,{}).get('decision')!='confirmed'])
    if not state['jobs']:
        slots = state['limit'] - len(state['history'])
        verifying = any(item['job']['role']=='verify' for item in state['history'])
        search = slots - int(state['limit']>1)
        if not verifying and todo and search>0:
            state['round'] += 1
            for group in pack(todo,attempted,search)[:state['width']]:
                issue(state,'review',paths=group)
        elif not verifying and slots and claims:
            state['round'] += 1
            issue(state,'verify',claims=[dict(key=k,check=v) for k,v in claims.items()],
                  scope=[p for k,p in paths.items() if any(k in c['paths'] for c in claims.values())])
    state['remaining'] = state['limit']-len(state['history'])-len(state['jobs'])
    state['status'] = 'waiting' if state['jobs'] else 'stopped'
    state['seal'] = fingerprint(state)
    return state


def wave(payload, replies=(), limit=None, width=None, export=False):
    require(isinstance(payload,dict),'Expected a map or saved session')
    if 'format' in payload:
        require(limit is None and width is None,'Cannot reset a running budget')
        state = deepcopy(payload)
        seal = state.pop('seal',None)
        require(state['format']==FORMAT and seal==fingerprint(state),'Session changed')
        require(state['digest']==pl.digest(),'Catalog changed')
        # Early pilot sessions used positional IDs. Never silently detach a verdict.
        for job in state['jobs'] + [item['job'] for item in state['history']]:
            if job['role']=='verify':
                expected = [dict(key=k,check=v) for k,v in findings(state).items()]
                require(job['claims']==expected,'Verification keys changed. Use the original kit')
    else:
        require(not export and not replies,'Start a session first')
        plan = deepcopy(payload)
        report = coverage(plan)
        require(not report['unassigned'],'Assign or exclude every entry first')
        require(not any(op.get('observations') for op in plan['audit']['operations']),
                'Start with a fresh selection or resume the saved session')
        allowed={r['id'] for r in pl.load()[2] if 'operation' in r['scopes']}
        for op in plan['audit']['operations']:
            require(all(obj['id'] in allowed for obj in op.get('obligations',[])),
                    'Map obligations require operation scope')
            require(strings(op['paths'])==op['paths'],'Use canonical path names')
            require('source' in op or set(op['paths'])==set(op['entries']),
                    'Confirm custom paths before assignment')
        limit = plan.get('budget',5) if limit is None else limit
        width = 2 if width is None else width
        require(type(limit) is int and 0<=limit<=8 and type(width) is int and 1<=width<=8,
                'Expected limit 0..8 and width 1..8')
        plan['audit']['digest'] = report['digest']
        state = dict(format=FORMAT,plan=plan,digest=report['digest'],limit=limit,width=width,
                     session=token_hex(16),history=[],round=0,jobs=[])
    for reply in replies:
        accept(state,reply)
    if replies:
        coverage(materialize(state,provisional=True))
        coverage(materialize(state))
    if export:
        require(not replies,'Save replies before export')
        plan = materialize(state)
        coverage(plan)
        return plan
    return advance(state)


def render_session(payload):
    """Render the verified task projection and keep withheld claims visible separately."""
    from html import escape as e
    from deep_audit import render_coverage
    plan = wave(payload,export=True)
    report = coverage(plan)
    html = render_coverage(plan,report)
    progress = payload['progress']
    skipped = sum(g.get('SKIPPED',0) for g in report['coverageByKind'].values())
    sampled = defaultdict(set)
    for _,check in records(payload):
        for path in check['paths']:
            sampled[path].add(check['id'])
    single = sum(len(ids)==1 for ids in sampled.values())
    metrics = [(f"{progress['started']} / {progress['paths']}",'Начатые пути'),
               (progress['decided'],'Пути с PASS или принятым FAIL'),
               (skipped,'Пары путь × правило без проверки'),
               (len(progress['held']),'На независимой сверке')]
    cards = ''.join(f'<article><b>{n}</b>{label}</article>' for n,label in metrics)
    parts = ['<h2>TL;DR</h2><section class="metrics">'+cards+'</section>',
             f'<p>Только один ID проверяли на <b>{single} из {len(sampled)}</b> начатых путей. '
             'Охват входов не показывает глубину аудита.</p>',
             f"<p>Волны · {payload['round']}　Ответы · {len(payload['history'])}/{payload['limit']}"
             f"　Ожидаются · {len(payload['jobs'])}</p>",
             f'<a href="#tasks">Задачи ({len(report["tasks"])})</a> · <a href="#matrix">Матрица</a>']
    if report['tasks']:
        first = report['tasks'][0]
        parts.append('<article><b>Первой разберите · '+e(first['priority'])+'</b><p>'+
                     e(first['cause'])+'</p>'+e(first['consequence'])+'</article>')
    parts.append('<h2>Ход проверки</h2>')
    for item in payload['history']:
        job,reply=item['job'],item['reply']
        title=f"Волна {job['round']} · № {job['number']}"
        if 'unavailable' in reply:
            parts.append('<article>'+title+' · Нет результата · '+e(reply['unavailable'])+'</article>')
        elif job['role']=='review':
            checked = set(k for c in reply['checks'] for k in c['paths'])
            parts.append(f"<article>{title} · Проверено хотя бы одно свойство на "
                         f"{len(checked)} из {len(job['paths'])} назначенных путей</article>")
        else:
            parts.append(f"<article>{title} · Перепроверено выводов · {len(reply['verdicts'])}</article>")
    decisions = {v['key']:v for item in payload['history'] for v in item['reply'].get('verdicts',[])}
    verdicts = {'confirmed':'Подтверждено','disputed':'Оспорено','unknown':'Недостаточно данных'}
    claims = findings(payload)
    if claims:
        parts.append('<h2>Перепроверка замечаний</h2>')
    for key,row in claims.items():
        v = decisions.get(key,{})
        parts.append('<details><summary>'+key+' · '+verdicts.get(v.get('decision'),'Нет вердикта')+
                     ' · '+e(row['cause'])+'</summary><p>'+e(row['source'])+
                     '</p><p>'+e(v.get('source','Требуется перепроверка'))+'</p></details>')
    parts.append('<h2>Следующие шаги</h2>')
    if payload['jobs']:
        parts.append('<p>Соберите ответы по активным назначениям. Продолжите с сохранённого состояния.</p>')
    if single:
        parts.append('<p>На путях с одним ID выберите операцию с самым дорогим отказом. '
                     'Сверьте результат у вызывающей стороны и фактическое состояние после отказа.</p>')
    if progress['held']:
        parts.append('<p>Разберите до планирования · '+', '.join(progress['held'])+'</p>')
    if progress['untouched']:
        parts.append('<p>Проверьте пропущенные пути · '+e(', '.join(progress['untouched']))+'</p>')
    parts.append('<p>Сверьте открытые свойства по матрице ниже. Очередь карты показывает возможное продолжение в отдельном бюджете.</p>')
    marker='</h1>'
    return html.replace(marker,marker+'\n'.join(parts),1)
