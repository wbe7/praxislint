"""Evidence-bound business operations and failure scenarios over a frozen map."""
from collections import Counter, defaultdict
from copy import deepcopy
from html import escape
import re

import audit
import lifecycle
import flow_sources
import invariants
from assessment import array, fields, require, strings, text
from discovery import fingerprint

FORMAT = 'praxislint-flows-1'
TRAITS = ('effect','remote','retry','concurrent','queue','stream','durable','destructive',
          'batch','handoff','artifact','scheduled') + invariants.TRAITS
# Scenario names describe questions, never a finding or its expected answer.
CASES = (
    ('interruption', (), 'Прерви мысленно один шаг. Как различить успех, отказ и неизвестный итог?'),
    ('lost-result', ('effect','retry'), 'Результат потерян после исполнения. Что произойдёт при повторе?'),
    ('partial', ('durable','batch','destructive'), 'Как восстановиться после частичной записи или прерывания серии?'),
    ('dependency', ('remote',), 'Разбери зависание или некорректный ответ зависимости на границе обмена.'),
    ('overlap', ('concurrent','scheduled'), 'Могут ли два исполнителя завершиться в обратном порядке? Что сохранится?'),
    ('delivery', ('queue','handoff'), 'Один участник завершил работу, следующий не подтвердил приём. Кто продолжит?'),
    ('stream-end', ('stream',), 'Что увидят обе стороны при обрыве или неполном завершении потока?'),
    ('readback', ('artifact',), 'Может ли следующий шаг прочитать и проверить результат предыдущего на границе объёма?'),
)


def scenarios(flow):
    traits=set(flow['traits'])
    extra=invariants.questions(flow) if 'evidence' in flow or traits.intersection(invariants.TRAITS) else []
    return extra+[dict(id=key,question=question) for key,when,question in CASES
            if not when or traits.intersection(when)]+list(lifecycle.cycles(flow))


def resource(path):
    """Suggest families within a registration site. Do not infer a workflow."""
    label=path.get('label',path['operation'])
    if path.get('surface')=='http':
        parts=label.split(maxsplit=1)
        if len(parts)==2 and parts[1].startswith('/'):
            tokens=[s for s in parts[1].split('/') if s and not re.fullmatch(r'v[0-9]+',s)]
            if tokens:
                return '/'+tokens[0]
    return label


def validate(flow,paths):
    fields(flow,'id name paths effect source risk reason stages traits','cycles evidence')
    for k in ('name','effect','source','reason'):
        text(flow[k])
    require(isinstance(flow['id'],str) and re.fullmatch('[a-z][a-z0-9-]{0,62}',flow['id']),
            'Use a stable lowercase operation id')
    require(flow['risk'] in ('high','medium','low'),'Supply a justified risk')
    keys=strings(flow['paths'])
    require(keys and keys==flow['paths'],'Unknown or empty operation paths')
    if not set(keys)<=set(paths):
        missing = [k for k in keys if k not in paths and re.fullmatch(r'E[1-9][0-9]{0,8}',k)]
        hint = ' · Missing entries ' + ', '.join(missing[:8]) if missing else ''
        if len(missing)>8:
            hint += ', ...'
        raise ValueError('Unknown or empty operation paths'+hint+' · Check the map revision and options')
    if 'evidence' in flow:
        invariants.validate(dict(paths=flow['paths'],at=flow['source'],promise=flow['name'],
                                 effect=flow['effect'],risk=flow['risk'],reason=flow['reason'],
                                 evidence=flow['evidence'],traits=flow['traits']),paths,TRAITS)
    traits=strings(flow['traits'])
    require(traits==flow['traits'] and set(traits)<=set(TRAITS),'Unsupported operation trait')
    require(len(array(flow['stages']))>=2,'Identify the entry and the final observable stage')
    for stage in flow['stages']:
        fields(stage,'name source')
        text(stage['source'])
    names=[s['name'] for s in flow['stages']]
    require(strings(names)==names,'Use canonical stage names')
    list(lifecycle.cycles(flow))


def compile_map(plan,selected):
    require(isinstance(plan,dict) and isinstance(plan.get('audit'),dict),'Expected an operation map')
    clean=deepcopy(plan)
    if 'budget' in clean:
        cap=clean.pop('budget')
        require(type(cap) is int and cap>=0,'Invalid map budget')
    audit.start(clean,0,1)
    paths=audit.mapped_paths(plan)
    grouped=defaultdict(list)
    owners=defaultdict(list)
    for flow in array(selected):
        validate(flow,paths)
        for k in flow['paths']:
            owners[k].append(flow['id'])
    strings([f['id'] for f in selected])
    for k,path in paths.items():
        grouped[path['component'],path['operation'],resource(path)].append(k)
    candidates=[dict(component=component,operation=operation,resource=name,paths=keys)
                for (component,operation,name),keys in grouped.items()]
    entries=[dict(key=k,label=p.get('label',p['path']),source=p.get('source',''),
                  operations=owners[k]) for k,p in paths.items()]
    return dict(format=FORMAT,revision=plan['audit']['revision'],mapDigest=fingerprint(clean),
                candidates=candidates,entries=entries,flows=deepcopy(selected),
                unassigned=[k for k in paths if not owners[k]],
                shared=[k for k in paths if len(owners[k])>1],
                scenarios=sum(len(scenarios(f)) for f in selected))


def from_cards(plan,cards,critical=(),bounds=None):
    paths=audit.mapped_paths(plan)
    selected={}
    for card in array(cards):
        invariants.validate(card,paths,TRAITS,bounds)
        require('promise' in card,'Use confirmed promises to compile a flow map')
        flow=invariants.operation(card,paths,critical)
        selected[flow['id']]=flow
    return compile_map(plan,list(selected.values()))


def assignments(plan,document,size):
    require(isinstance(document,dict) and document.get('flows'),'Confirm at least one business operation')
    expected=compile_map(plan,document['flows'])
    require(fingerprint(document)==fingerprint(expected),'Wrong map or stale business operation index')
    paths=audit.mapped_paths(plan)
    for flow in sorted(expected['flows'],key=lambda f:('high','medium','low').index(f['risk'])):
        require(len(flow['paths'])<=size,'Review the scope or increase --batch-size for this operation')
        yield dict(role='trace',intent='scenario',flow=flow,scenarios=scenarios(flow),
                   paths=[paths[k] for k in flow['paths']])


def validate_results(job,reply,rows,scenario_history=None):
    """Tie every scenario to specific checks or an explicit evidence gap."""
    require(job['role']=='trace' and job.get('intent')=='scenario','Unexpected scenario answer')
    keys={p['key'] for p in job['paths']}
    validate(job['flow'],keys)
    expected_cases=scenarios(job['flow'])
    if 'resumeCases' in job:
        focus=job['resumeCases']
        require(isinstance(focus,dict) and focus and set(focus)<={c['id'] for c in expected_cases},
                'Expected open scenario questions')
        for question in focus.values():
            text(question)
        expected_cases=[c for c in expected_cases if c['id'] in focus]
    require(keys==set(job['flow']['paths']) and job['scenarios']==expected_cases,
            'Inconsistent scenario assignment')
    expected={c['id']:c for c in job['scenarios']}
    refs={(p,r['id'],r.get('aspect')):r for r in rows for p in r['paths']}
    observations=set() if scenario_history is None else scenario_history
    for result in array(reply.get('results')):
        fields(result,'case source','checks fault persisted observed recovery counterexample nextCheck comparison')
        key=text(result['case'])
        require(key==result['case'] and key in expected,'Unknown or duplicate scenario')
        case=expected.pop(key)
        allowed=case.get('paths',keys)
        text(result['source'])
        if 'nextCheck' in result:
            fields(result,'case source nextCheck')
            text(result['nextCheck'])
            continue
        for name in ('fault','persisted','observed','recovery','counterexample'):
            text(result.get(name))
        if 'evidence' in job['flow']:
            observation=(job['flow']['id'],) + tuple(' '.join(result[k].casefold().split()) for k in
                              ('fault','persisted','observed','recovery','counterexample'))
            require(observation not in observations,'Do not reuse one result for distinct failure scenarios')
            observations.add(observation)
        if key=='contract':
            comparison=result.get('comparison')
            fields(comparison,'code docs test')
            for note in comparison.values():
                text(note)
        else:
            require('comparison' not in result,'Comparison belongs to the contract case')
        linked=set()
        for link in array(result.get('checks')):
            fields(link,'path id','aspect')
            pair=(text(link['path']),text(link['id']),text(link['aspect']) if 'aspect' in link else None)
            require(pair==(link['path'],link['id'],link.get('aspect')) and pair[0] in allowed and pair in refs and pair not in linked
                    and audit.attempted_check(refs[pair]),'Invalid scenario check reference')
            linked.add(pair)
        require(linked,'Provide a check or a concrete nextCheck')
    require(not expected,'Every assigned scenario needs a result or a specific evidence gap')


def coverage(state,report):
    """Compute outcomes after projection, including any rejected or disputed checks."""
    document=state['flows']
    def address(r, path):
        return r['key'].split('.')[0],path,r['id'],r.get('aspect')
    refs = {address(r,p):[r] for r in report['checks'] for p in r['paths']}
    original = {}
    for check in report['checks']:
        amendment = check.get('amendment', {})
        if amendment.get('stage') == 'confirmed' and 'suspended' in amendment:
            old = amendment['suspended']
            if 'flow' in old:
                for path in old['paths']:
                    key = address(old,path)
                    original[key] = old['key']
                    refs.setdefault(key,[]).append(check)
    answers={}
    traced=set()
    for item in state['history']:
        job,reply=item['job'],item['reply']
        if job.get('intent')!='scenario':
            continue
        for s in reply.get('subjects',[]):
            if s['scope']=='operation' and any(audit.attempted_check(c) for c in s['checks']):
                traced.update((job['flow']['id'],k) for k in s['paths'])
        assigned={c['id']:c.get('paths',job['flow']['paths']) for c in job['scenarios']}
        for row in reply.get('results',[]):
            links = [('F'+str(job['number']),v['path'],v['id'],v.get('aspect')) for v in row.get('checks',[])]
            checks = [r for link in links for r in refs[link]]
            if any(link in original for link in links):
                row = dict(row, originalRefs=[original.get(link,refs[link][0]['key']) for link in links])
            outcomes={r['status'] for r in checks if r['scope']=='operation'}
            linked={k for r in checks if r['scope']=='operation' for k in r['paths']}
            missing=[k for k in assigned[row['case']] if k not in linked] if checks else []
            if missing:
                outcomes.add('UNKNOWN')
            if any(r['scope']!='operation' and r['status']!='PASS' for r in checks):
                outcomes.add('UNKNOWN')
            status=('FAIL' if 'FAIL' in outcomes else 'PASS' if outcomes=={'PASS'}
                    else 'PARTIAL' if 'PARTIAL' in outcomes or 'PASS' in outcomes else 'UNKNOWN')
            answers[job['flow']['id'],row['case']]=dict(row,status=status,unlinked=missing,
                    open=not outcomes or bool(outcomes-{'PASS','FAIL'}),refs=[r['key'] for r in checks])
    results=[]
    untraced=[]
    for flow in document['flows']:
        missing=[k for k in flow['paths'] if (flow['id'],k) not in traced]
        untraced.extend(dict(flow=flow['id'],path=k) for k in missing)
        for case in scenarios(flow):
            result=answers.get((flow['id'],case['id']),dict(status='SKIPPED',open=True,refs=[]))
            if set(missing).intersection(case.get('paths',flow['paths'])) and result['status'] not in ('UNKNOWN','SKIPPED'):
                result=dict(result,status='FAIL' if result['status']=='FAIL' else 'PARTIAL',open=True)
            if 'cycle' in case:
                result=dict(result,paths=case['paths'],stage=case['stage'])
            results.append(dict(result,flow=flow['id'],case=case['id'],question=case['question']))
    measured={}
    issues=[]
    if 'depthPlan' in state:
        coverage=flow_sources.check_map(document,state['depthPlan']['bounds'],results,report['checks'])
        measured['flowSources']=coverage
        issues=coverage['open']
        flow_sources.annotate(results,issues)
    counts=Counter(r['status'] for r in results)
    cycles=[c for f in document['flows'] for c in lifecycle.summary(f,[r for r in results if r['flow']==f['id']],issues)]
    return dict(**measured,**({'cycles':cycles} if cycles else {}),results=results,untraced=untraced,counts=dict(counts),total=len(results),open=sum(r['open'] for r in results),
                flows=document['flows'],unassigned=document['unassigned'],shared=document['shared'])


def section(data, issues=()):
    grouped=defaultdict(list)
    for r in data.get('results',[]):
        grouped[r['flow']].append(r)
    html=['<h2 id="scenarios">Бизнес-операции и сценарии отказа</h2>']
    html.append(f'<p>Операций · {len(data["flows"])} · Входов вне выбранных операций · '
                f'{len(data["unassigned"])} · Общих входов · {len(data["shared"])}</p>')
    if 'total' in data:
        html.append(f'<p>Вопросов по сценариям · {data["total"]} · Незакрытых · {data["open"]}</p>'
                    '<p>Одна проверка может относиться к нескольким вопросам. '
                    'Для каждой ветви отдельно сверьте наблюдаемый результат и источник.</p>')
    for flow in data['flows']:
        html.append(f'<article id="flow-{escape(flow["id"])}"><span class="tag">{escape(flow["risk"])}</span>'
                    f'<h3>{escape(flow["name"])}</h3><p>{escape(flow["effect"])}</p>'
                    f'<p>{escape(flow["reason"])}</p><small>{escape(flow["source"])}</small>'
                    f'<p>Входы · {escape(", ".join(flow["paths"]))}</p><ol>')
        for stage in flow['stages']:
            html.append(f'<li>{escape(stage["name"])} · <small>{escape(stage["source"])}</small></li>')
        html.append('</ol>')
        for item in flow.get('evidence',[]):
            html.append(f'<p>{escape(item["kind"])} · <code>{escape(item["at"])}</code></p>')
        html.append(lifecycle.section(flow,grouped[flow['id']],issues))
        missed=[v['path'] for v in data.get('untraced',[]) if v['flow']==flow['id']]
        if missed:
            html.append('<p class="notice">Без проверки операции · '+escape(', '.join(missed))+'</p>')
        if 'results' not in data:
            html.extend('<p>'+escape(c['question'])+'</p>' for c in scenarios(flow))
        for r in grouped[flow['id']]:
            label=r['case']+' · '+lifecycle.result_label(r)
            html.append(f'<details class="row"><summary>{escape(label)} · {escape(r["question"])}</summary>')
            for key in r.get('sourceIssues',[]):
                html.append('<p class="notice">Проверьте ссылку · '+escape(key)+'</p>')
            for field,title in [('fault','Отказ'),('persisted','Состояние'),('observed','Наблюдаемый результат'),
                                ('recovery','Восстановление'),('counterexample','Контрпример'),
                                ('source','Основание'),('nextCheck','Что выяснить')]:
                if field in r:
                    html.append(f'<p><b>{title}</b> · {escape(r[field])}</p>')
            for kind,value in r.get('comparison',{}).items():
                html.append(f'<p>{escape(kind)} · {escape(value)}</p>')
            if r.get('unlinked'):
                html.append('<p>Без связанной проверки · '+escape(', '.join(r['unlinked']))+'</p>')
            if 'originalRefs' in r:
                html.append('<small>Исходные проверки · '+escape(', '.join(r['originalRefs']))+'</small>')
            if r['refs']:
                html.append('<small>Связанные проверки · '+escape(', '.join(r['refs']))+'</small>')
            html.append('</details>')
        html.append('</article>')
    return ''.join(html)


def html(document):
    from audit_view import HEAD
    body=[HEAD.replace('Углублённый аудит','Карта операций'),'<header><b>PraxisLint · Карта операций</b>',
          f'<h1>{len(document["entries"])} входов · {document["scenarios"]} сценариев</h1>',
          '<p>'+escape(document['revision'])+'</p></header>',section(document),
          ]
    if 'activity' in document:
        import activity
        body.append(activity.section(document['activity']))
    body.extend(['<h2>Кандидаты по месту регистрации и ресурсу</h2>',
                 '<p>Группировка служит ориентиром. Подтвердите результат и связи по коду и контрактам.</p>'])
    by_key={e['key']:e for e in document['entries']}
    for group in document['candidates']:
        body.append('<details class="block"><summary>'+escape(group['resource'])+' · '+
                    escape(group['component'])+f' · {len(group["paths"])}</summary>')
        for key in group['paths']:
            entry=by_key[key]
            body.append('<p>'+escape(' · '.join([key,entry['label'],entry['source'],
                        ', '.join(entry['operations']) or 'Вне выборки']))+'</p>')
        body.append('</details>')
    return ''.join(body)+'</body></html>'
