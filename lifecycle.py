"""Scoped questions for the execution of a job or the lifetime of one data object."""
from html import escape
import re

from assessment import fields, array, require, strings, text

PHASES = {
    'background': {
        'start': 'Что инициирует запуск, с каким состоянием он начинается после простоя?',
        'claim': 'Кто владеет заданием? Сопоставь конкурирующие попытки и истечение права обработки.',
        'progress': 'Как фиксируется продвижение? Проверь объём чуть больше одной партии и отказ посередине.',
        'stop': 'Что успеет завершиться при остановке с остатком работы? Учти общий срок и ошибки последнего шага.',
        'restart': 'Проследи следующий запуск после незавершённой остановки. Раздели сохранность данных и доступность.',
    },
    'data': {
        'write': 'Кто формирует объект? Что видит читатель при частичной публикации?',
        'store': 'Какие версии, сроки, границы объёма и связанные копии реально поддерживает хранилище?',
        'read': 'Сопоставь допустимые результаты записи с реальным читателем. Проверь формат, объём и неполные данные.',
        'delete': 'Как отличить удаление от временной недоступности? Что останется в зависимых записях и копиях?',
        'restore': 'После восстановления из более раннего состояния что может потеряться или появиться повторно?',
    },
}


def cycles(flow):
    entries=array(flow.get('cycles',[]))
    names={s['name'] for s in flow['stages']}
    seen=set()
    for cycle in entries:
        fields(cycle,'id name kind steps')
        key=text(cycle['id'])
        require(key==cycle['id'] and re.fullmatch('[a-z][a-z0-9-]{0,62}',key)
                and key not in seen,'Invalid or duplicate cycle ID')
        seen.add(key)
        name=text(cycle['name'])
        kind=text(cycle['kind'])
        require(kind==cycle['kind'] and kind in PHASES,'Unknown lifecycle kind')
        steps=cycle['steps']
        fields(steps,' '.join(PHASES[kind]))
        active=0
        for phase,question in PHASES[kind].items():
            step=steps[phase]
            ident=f'{key}/{phase}'
            if isinstance(step,dict) and 'excluded' in step:
                fields(step,'excluded source')
                text(step['excluded'])
                text(step['source'])
                continue
            fields(step,'paths stage')
            paths=strings(step['paths'])
            require(paths and paths==step['paths'] and set(paths)<=set(flow['paths']),
                    'Use confirmed paths of this operation')
            stage=text(step['stage'])
            require(stage in names and stage==step['stage'],'Reference a named stage of this operation')
            active+=1
            yield dict(id=ident,question=f'{name} · {stage} · {question}',paths=paths,
                       cycle=key,phase=phase,stage=stage)
        require(active,'A lifecycle needs at least one applicable step')


def excluded_issues(issues, flow, cycle, phase):
    field = 'cycle/'+cycle['id']+'/'+phase
    return [r['key'] for r in issues if r['flow']==flow['id'] and r['field']==field]


def summary(flow, results, issues=()):
    by_case={r['case']:r for r in results}
    for cycle in flow.get('cycles',[]):
        steps=[]
        for phase in PHASES[cycle['kind']]:
            case=cycle['id']+'/'+phase
            step=cycle['steps'][phase]
            if 'excluded' in step:
                keys = excluded_issues(issues, flow, cycle, phase)
                if keys:
                    steps.append(dict(phase=phase,status='UNKNOWN',reportedStatus='N/A',
                                      open=True,sourceIssues=keys,**step))
                else:
                    steps.append(dict(phase=phase,status='N/A',**step))
            else:
                row=by_case[case]
                steps.append(dict(case=case,phase=phase,status=row['status'],open=row['open'],
                                  refs=row['refs'],**step))
        yield dict(flow=flow['id'],id=cycle['id'],kind=cycle['kind'],name=cycle['name'],steps=steps)


def result_label(row):
    """A scenario can reuse a check. Its status never certifies branch behavior."""
    status = row['status']
    if status == 'SKIPPED':
        return 'SKIPPED · без разбора'
    if not row.get('refs'):
        return status + ' · нет данных связанных проверок'
    label = 'Связанные проверки · ' + status
    if row['open']:
        label += ' · есть вопросы'
    return label + ' · исход ветви сверяйте отдельно'


def section(flow,results,issues=()):
    status={r['case']:result_label(r) for r in results}
    parts=[]
    for cycle in flow.get('cycles',[]):
        parts.append('<h4>'+escape(cycle['name'])+' · '+escape(cycle['kind'])+'</h4><ol>')
        for phase in PHASES[cycle['kind']]:
            step=cycle['steps'][phase]
            label=('N/A · '+step['excluded']+' · '+step['source'] if 'excluded' in step
                   else step['stage']+' · '+', '.join(step['paths']))
            key=cycle['id']+'/'+phase
            keys = excluded_issues(issues, flow, cycle, phase)
            if keys:
                label='UNKNOWN · Проверьте основание исключения · '+', '.join(keys)
            if key in status:
                label=status[key]+' · '+label
            parts.append('<li>'+escape(phase+' · '+label)+'</li>')
        parts.append('</ol>')
    return ''.join(parts)
