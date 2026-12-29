"""A reviewable proposal over one backlog. Only a project file supplies owner decisions."""
from copy import deepcopy

from assessment import array, fields, require, strings, text
from discovery import fingerprint
from backlog import NO_QUALITY_REVIEW

FORMAT = 'praxislint-roadmap-1'
TIMING = {'first':'Сначала','next':'Следом','later':'Отложить'}
PURPOSE = {'reconsider':'Пересмотреть решение', 'verify':'Уточнить основание',
           'evaluate':'Оценить инициативу', 'propose':'Обсудить задачу',
           'accepted':'Исходная задача принята владельцем'}
KEEP = ('rejected','deferred','accepted-risk')
NOTICE = 'Рекомендации для обсуждения. Решения владельца, приоритеты и условия передачи остаются в бэклоге.'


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


def rows(plan):
    """Use identical fields and order in every human-readable view."""
    yield 'Предлагаемый порядок', NOTICE
    if not plan['steps']:
        yield 'Первое действие', 'Нет доступных предложений. Сверьте вопросы и сохранённые решения.'
    items = {item['key']:item for item in plan['backlog']['items']}
    for i,step in enumerate(plan['steps'],1):
        item = items[step['key']]
        yield str(i)+' · '+TIMING[step['timing']], step['key']+' · '+PURPOSE[step['purpose']]
        yield 'Карточка', item['title']
        if item['lane'] == 'review':
            if item['decision']:
                yield 'Прежнее решение на пересмотре', item['decision']['status']
            for reason in item['reviewReasons']:
                yield 'Причина пересмотра', reason
        elif item['decision']:
            yield 'Статус владельца', item['decision']['status']
            for name,label in [('due','Согласованный срок'),('compensation','Компенсация риска')]:
                if name in item['decision']:
                    yield label, item['decision'][name]
        yield 'Предлагаемое действие', step['action']
        yield 'Почему', step['reason']
        yield 'Основание', step['source']
        if step.get('after'):
            yield 'Зависит от', ' · '.join(step['after'])
        for field,label in [('cost','Затраты'),('fallback','Пока можно'),('trigger','Вернуться при условии')]:
            if field in step:
                yield label, step[field]
    for item in plan['retained']:
        decision = item['decision']
        yield 'Сохранено решение', item['key']+' · '+decision['status']+' · '+decision['reason']
        yield 'Пересмотр', ' · '.join([decision['review'],*decision['triggers']])
        if 'compensation' in decision:
            yield 'Компенсация риска', decision['compensation']
        if 'due' in decision:
            yield 'Согласованный срок', decision['due']
