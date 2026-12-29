"""One evidence-directed sweep after discovery. Missing answers are never passes."""
from collections import defaultdict
from html import escape

import depth
from assessment import array, fields, require, strings, text
from discovery import fingerprint


def requests(state, rows, profiles):
    result={}
    def add(**spec):
        key='Q-'+fingerprint(spec)[:20]
        result[key]=dict(key=key,**spec)
    # A missing attachment is a prompt to look for evidence, not a deficiency.
    for flow in state.get('flows',{}).get('flows',[]):
        if 'evidence' not in flow:
            continue
        attached={r['kind'] for r in flow['evidence']}
        for kind in ('docs','test'):
            if kind not in attached:
                add(kind=kind,path=flow['paths'][0],flow=flow['id'],paths=flow['paths'],
                    promise=flow['name'],source=flow['source'])
    # Narrow only unresolved, actually attempted operation checks. Never infer
    # facts for a sibling entry, different target or the whole repository.
    questions={r['key'] for r in rows if r['scope']=='operation'
               and r['status'] in ('PARTIAL','UNKNOWN')}
    for (scope,target,paths),levels in profiles:
        if scope!='operation' or not paths:
            continue
        path=paths[0]
        for rule,level in levels.items():
            if questions.isdisjoint(level.get('checks',())) or level['ceiling'] not in ('must','should'):
                continue
            for fact in level['unknown']:
                context={}
                if 'obligation' in level:
                    context['obligation']=level['obligation']
                if fact in level.get('mapConflicts',[]):
                    context['mapConflict']=True
                add(kind='fact',path=path,fact=fact,target=target,rule=rule,**context)
    return result


def validate(job,reply,bounds):
    if 'clarifications' not in reply:
        return
    require(job.get('intent')=='follow-up' and job['role']=='trace' and job.get('recheck'),
            'Clarifications require an assigned follow-up')
    pending={q['key']:q for q in job['recheck']}
    for row in array(reply['clarifications']):
        fields(row,'key status note','at')
        key=text(row['key'])
        require(key==row['key'] and key in pending,'Unexpected clarification')
        question=pending.pop(key)
        status=row['status']
        text(row['note'])
        require(status in ('verified','excluded','unknown'),'Invalid clarification status')
        if status!='unknown' or 'at' in row:
            depth.location(row.get('at'),bounds)
        if question.get('mapConflict'):
            require(status=='unknown','Reconcile conflicting map sources and rebuild the profile first')
        if question['kind']=='fact' and status!='unknown':
            require(status=='verified' and any(
                isinstance(s,dict) and s.get('scope')=='operation' and s.get('target')==question['target']
                and question['path'] in array(s.get('paths',[])) and isinstance(s.get('facts'),dict)
                and type(s['facts'].get(question['fact'])) is bool
                and any(isinstance(c,dict) and c.get('id')==question['rule']
                        for c in array(s.get('checks'))) for s in array(reply.get('subjects'))),
                'Restate the scoped fact and reassess the affected check')


def coverage(state,rows,profiles):
    questions=requests(state,rows,profiles)
    answers=defaultdict(list)
    for record in state['history']:
        for reply in record['reply'].get('clarifications',[]):
            answers[reply['key']].append(reply)
    pending=[]
    for key,q in questions.items():
        history=answers[key]
        q['history']=history
        q['status']=history[-1]['status'] if history else 'unanswered'
        if q['status'] in ('unanswered','unknown'):
            pending.append(key)
    result=dict(questions=list(questions.values()),open=pending)
    # Previously issued questions can outlive the selection logic. Keep the
    # evidence visible, without treating retired questions as open or passed.
    retired={}
    for record in state['history']:
        for q in record['job'].get('recheck',[]):
            key=q['key']
            if key not in questions and answers[key]:
                retired[key]=dict(q,history=answers[key],status='retired')
    if retired:
        result['retired']=list(retired.values())
    return result


def jobs(state,report,paths,coverage):
    """Batch by entry. Include unresolved promises even after blind retries."""
    todo=defaultdict(list)
    for key in report['invariantCoverage']['open']+report['untouched']:
        todo[key]
    pending=set(coverage['open'])
    for q in coverage['questions']:
        if q['key'] in pending:
            todo[q['path']].append({k:v for k,v in q.items() if k not in ('history','status')})
    ordered=sorted(todo,key=lambda k:k not in state['critical'])
    for i in range(0,len(ordered),state['batchSize']):
        group=ordered[i:i+state['batchSize']]
        yield dict(role='trace',intent='follow-up',paths=[paths[k] for k in group],
                   recheck=[q for k in group for q in todo[k]])


def section(data):
    labels={'docs':'Документы','test':'Тесты','fact':'Факт профиля'}
    rows=['<details class="block"><summary>Дополнительная сверка · открыто '
          f'{len(data["open"])} из {len(data["questions"])}</summary>']
    for q in data['questions']+data.get('retired',[]):
        title=q['promise'] if 'promise' in q else ' · '.join((q['target'],q['rule'],q['fact']))
        if q.get('mapConflict'):
            title+=' · Сверить противоречивые источники карты'
        if 'obligation' in q:
            title+=' · '+q['obligation']['promise']+' · '+q['obligation']['source']
        rows.append('<p><b>'+labels[q['kind']]+'</b> · '+escape(q['path'])+' · '+
                    escape(title)+' · '+escape(q['status'])+'</p>')
        for a in q['history']:
            rows.append('<p>'+escape(a.get('at',''))+' · '+escape(a['note'])+'</p>')
    return ''.join(rows)+'</details>'


def for_backlog(data):
    """Keep explicit unknowns reachable in the next evidence collection round."""
    require(isinstance(data,dict),'Expected clarification coverage')
    pending=set(strings(data.get('open',[])))
    for q in array(data.get('questions',[])):
        require(isinstance(q,dict),'Expected a clarification')
        key=text(q.get('key'))
        status=q.get('status')
        require(status in ('unknown','unanswered','excluded','verified')
                and (key in pending)==(status in ('unknown','unanswered')),
                'Inconsistent clarification status')
        if key not in pending:
            continue
        pending.remove(key)
        kind=q.get('kind')
        require(kind in ('docs','test','fact'),'Unexpected clarification type')
        history=array(q.get('history',[]))
        path=text(q.get('path'))
        if kind=='fact':
            target=text(q.get('target'))
            prompt='Уточнить факт '+text(q.get('fact'))+' и повторить '+text(q.get('rule'))
            if q.get('mapConflict'):
                prompt='Согласовать источники и пересобрать карту. '+prompt
            if 'obligation' in q:
                from assessment import obligations
                obligations([q['obligation']],[q['rule']])
                prompt+=' · '+q['obligation']['promise']+' · '+q['obligation']['source']
            source=path
        else:
            target=text(q.get('promise'))
            prompt='Сверить руководство с реализацией' if kind=='docs' else 'Найти проверку всей последовательности'
            source=text(q.get('source'))
        if history:
            require(isinstance(history[-1],dict),'Expected an evidence response')
            prompt+=' · '+text(history[-1].get('note'))
        paths=strings(q.get('paths',[path]))
        require(path in paths,'Unexpected clarification path')
        yield dict(id='evidence/'+kind,key=key,scope='operation',category='question',target=target,
                   paths=paths,status='UNKNOWN',source=source,nextCheck=prompt)
    require(not pending,'Missing clarification')


def promise_questions(data):
    """Group the same open question without expanding an already resolved path."""
    require(isinstance(data,dict) and isinstance(data.get('unknown'),dict),'Expected invariant coverage')
    pending=set(strings(data.get('open')))
    groups=defaultdict(set)
    for path,cards in data['unknown'].items():
        # Older reports could omit an unknown from open when a different
        # promise was already assigned. Preserve those questions as well.
        text(path)
        for card in array(cards):
            require(isinstance(card,dict) and path in strings(card.get('paths')),'Invalid invariant question')
            groups[text(card.get('unknown'))].add(path)
            pending.discard(path)
    for path in sorted(pending):
        groups['Установить гарантию или обосновать исключение для входа '+path].add(path)
    for question,keys in groups.items():
        paths=sorted(keys)
        yield dict(id='evidence/promise',key='Q-'+fingerprint([question,paths])[:20],
                   scope='operation',category='question',target='Граница операции',paths=paths,
                   status='UNKNOWN',source=', '.join(paths),nextCheck=question)
