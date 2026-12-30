"""A reviewable proposal over one backlog. Only a project file supplies owner decisions."""
from copy import deepcopy

from assessment import array, fields, require, strings, text
from discovery import fingerprint
from backlog import NO_QUALITY_REVIEW, readiness

FORMAT = 'praxislint-roadmap-1'
TIMING = {'first':'Сначала','next':'Следом','later':'Отложить'}
PURPOSE = {'reconsider':'Пересмотреть решение', 'verify':'Уточнить основание',
           'evaluate':'Оценить инициативу', 'propose':'Обсудить задачу',
           'accepted':'Исходная задача принята владельцем'}
KEEP = ('rejected','deferred','accepted-risk')
NOTICE = 'Сверьте допуск и решение владельца. Приоритет риска сам по себе не задаёт очерёдность.'


def purpose(item):
    if item['lane']=='review':
        return 'reconsider' if item['decision'] else 'verify'
    if item['lane'] in KEEP:
        return None
    if (all(row['category']=='initiative' for row in item['evidence'])
            and item['handoffBlockers']==[NO_QUALITY_REVIEW]):
        return 'evaluate'
    if not item['readyForHandoff']:
        return 'verify'
    return 'accepted' if item['lane']=='accepted' else 'propose'


def assignment(data):
    """Bind advice to every input including holds, decisions and the measured context."""
    require(not data.get('matches',{}).get('unsettled'),'Resolve pending matches before planning')
    context = {k:data[k] for k in ('project','revision','digest','completion','stage','constraints',
                                    'signals','asOf','evidence','unmatched')}
    choices, retained = [], []
    for item in data['items']:
        kind = purpose(item)
        common = {k:item[k] for k in ('key','title','priority','lane','reviewReasons','handoffBlockers')}
        decision = item.get('decision')
        if decision:
            common['decision'] = {k:v for k,v in decision.items() if k not in ('owner','key')}
        if kind is None:
            retained.append(common)
            continue
        findings = [{k:r[k] for k in ('category','source','cause','consequence','fix','acceptance')}
                    for r in item['evidence']]
        for row in findings:
            row['source'] = text(row['source'])
        allowed = ['first','next']
        if not decision and kind in ('propose','evaluate'):
            allowed.append('later')
        choices.append(dict(common,purpose=kind,allowed=allowed,findings=findings))
    return deepcopy(dict(format=FORMAT,token=fingerprint([FORMAT,data]),context=context,
                         questions=len(data['questions']),choices=choices,retained=retained))


def apply(data, reply):
    """Return a separate envelope. Preserve the original backlog and any history seal."""
    request = assignment(data)
    fields(reply,'token steps')
    require(reply['token']==request['token'],'Changed backlog or project. Replan from the current assignment')
    remaining = {c['key']:c for c in request['choices']}
    steps = []
    earlier = set()
    for step in array(reply['steps']):
        fields(step,'key timing action reason source','after trigger cost fallback')
        for name in step.keys()-{'after'}:
            require(text(step[name])==step[name], 'Expected canonical text for '+name)
        choice = remaining.pop(step['key'],None)
        require(choice is not None,'Unexpected or repeated proposal key')
        timing = step['timing']
        require(timing in choice['allowed'],'Timing conflicts with the decision or review hold')
        require((timing=='first')==(not steps), 'Put exactly one first step at the beginning')
        require(not steps or timing!='next' or steps[-1]['timing']!='later','Put deferred work last')
        require(('trigger' in step)==(timing=='later'),'Give a review condition only for deferred work')
        after = step.get('after',[])
        require(strings(after)==after and set(after)<=earlier,'Dependencies must be earlier, active steps')
        sources = data['evidence']+[r['source'] for r in choice['findings']]
        require(step['source'] in sources,'Cite an exact project or item evidence reference')
        if timing!='later':
            earlier.add(step['key'])
        steps.append(dict(step,purpose=choice['purpose']))
    require(not remaining,'Account for all requested items')
    return deepcopy(dict(format=FORMAT,token=request['token'],steps=steps,
                         retained=request['retained'],backlog=data))


def step_rows(i, step, item):
    yield str(i)+' · '+TIMING[step['timing']], ' · '.join(filter(None, (
        PURPOSE[step['purpose']], item['priority'], step['key'])))
    yield 'Карточка', item['title']
    yield 'Допуск', readiness(item)
    if item['lane'] == 'review':
        if item['decision']:
            yield 'Прежнее решение на пересмотре', item['decision']['status']
        for reason in item['reviewReasons']:
            yield 'Причина пересмотра', reason
    elif item['decision']:
        yield 'Статус владельца', item['decision']['status']
        for name,label in [('due','Согласованный срок'),('review','Дата пересмотра'),
                           ('compensation','Компенсация риска')]:
            if name in item['decision']:
                yield label, item['decision'][name]
    label = 'Предлагаемое действие' if step['purpose'] in ('propose', 'accepted') else 'Для обсуждения'
    yield label, step['action']
    yield 'Почему', step['reason']
    if item['evidence']:
        row = item['evidence'][0]
        yield ('Последствие' if len(item['evidence']) == 1 else 'Пример последствия'), (
            row['consequence'] + ' · ' + row['source'])
    yield 'Основание шага', step['source']
    if step.get('after'):
        yield 'Зависит от', ' · '.join(step['after'])
    for field,label in [('cost','Затраты'),('fallback','Пока можно'),('trigger','Сигнал автора для пересмотра')]:
        if field in step:
            yield label, step[field]


def opening(plan):
    """The first move is advice, not a new owner decision or a sort by severity."""
    board = plan['backlog']
    yield 'План автора', NOTICE
    if plan['steps']:
        first = plan['steps'][0]
        item = next(i for i in board['items'] if i['key'] == first['key'])
        yield from step_rows(1, first, item)
    elif board['questions']:
        question = board['questions'][0]
        yield 'Первое действие', 'Уточните открытый вопрос. Пример из выборки · ' + question['nextCheck']
        yield 'Источник', question['source']
    elif plan['retained']:
        yield 'Первое действие', 'Сохраните решения владельца до очередной сверки их условий.'
    else:
        yield 'Первое действие', ('Для этого среза нет карточек. Сверьте в Brief, что стоит сохранить, '
                                  'на чём основан вывод и когда его пересмотреть. Вне выборки риски не оценены.')
    context = list(filter(None, (board.get('asOf'), board.get('stage'))))
    if board.get('constraints'):
        context.append(board['constraints'][0])
    if context:
        yield 'Контекст', ' · '.join(context)
    if not plan['steps'] and plan['retained']:
        yield from retained_rows(plan['retained'][0])


def following(plan):
    items = {item['key']:item for item in plan['backlog']['items']}
    for i,step in enumerate(plan['steps'][1:], 2):
        yield from step_rows(i, step, items[step['key']])
    start = 0 if plan['steps'] else 1
    for item in plan['retained'][start:]:
        yield from retained_rows(item)


def retained_rows(item):
    decision = item['decision']
    yield 'Сохранено решение', ' · '.join([item['key'], item['title'], decision['status'], decision['reason']])
    yield 'Дата пересмотра', decision['review']
    for trigger in decision['triggers']:
        yield 'Условие владельца', trigger
    if 'compensation' in decision:
        yield 'Компенсация риска', decision['compensation']
    if 'due' in decision:
        yield 'Согласованный срок', decision['due']


def rows(plan):
    """Use identical fields and order in every human-readable view."""
    yield from opening(plan)
    yield from following(plan)
