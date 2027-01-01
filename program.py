"""Resumable local practice, path and verification queues. No agent or tracker client."""
from argparse import Action, ArgumentError
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
import re
import sys

import audit
import continuity
import expected
import invariants
import recheck
import depth
import backlog
import evidence
import guarantees
import survey
import review_status
import flows as operations
import flow_sources
import praxislint as pl
from assessment import require, strings
from discovery import fingerprint
from waves import configure as wave_options, issue

FORMAT = 'praxislint-program-1'
CAUSE_REF_VERSION = 2
LIMITS = dict(quick=0, standard=4, deep=15, full=40, exhaustive=None)
DOMAINS = ('ARC DOC AGT', 'DEV TST', 'SEC PRV', 'API UX', 'DAT REL',
           'PERF OBS', 'DEL SUP OPS', 'AI')


def chunks(items, size):
    return [items[i:i+size] for i in range(0,len(items),size)]


def queues(plan, mode, size, critical, limit, reuse, shared=()):
    paths = audit.mapped_paths(plan)
    required = set(strings(critical))
    require(required <= paths.keys(), 'Unknown critical path')
    for key,path in paths.items():
        facts = path.get('common',[]) + path.get('context',{}).get('facts',[])
        if path['risk']=='high' or any(f['key']=='critical' and f['value'] is True for f in facts):
            required.add(key)
    ordered = survey.ordered(paths.values(),required)
    second = [p for p in ordered if p['key'] in required]
    if mode=='quick':
        return [], [p['key'] for p in second]
    groups = DOMAINS if mode in ('full','exhaustive') else audit.GROUPS
    if mode=='standard' or (limit is not None and limit<5):
        groups = [' '.join(groups)]
    areas = [group.split() for group in groups]
    codes = [code for group in areas for code in group]
    require(sorted(codes)==sorted(set(audit.prefix(r['id']) for r in pl.load()[2])),
            'Update program domains')
    tasks = [] if reuse else [dict(role='practice',areas=a,intent='overview') for a in areas]
    tasks.extend(traces(ordered,required,size,shared))
    return tasks, [p['key'] for p in second]


def traces(ordered,required,size,shared):
    # Reserve an early independent view of critical paths even in a short queue.
    tasks=[]
    for part in survey.batches(ordered,required,size,shared):
        tasks.append(dict(role='trace',intent='trace',paths=part))
        second=[p for p in part if p['key'] in required]
        if second:
            tasks.append(dict(role='trace',intent='independent',
                              paths=survey.ordered(second,required,reverse=True)))
    return tasks


def start(plan, mode='deep', limit=None, width=None, size=None, critical=None, project=None,
          sources=None, reuse=None, repo=None, support=None, mandates=None, boundaries=None):
    require(isinstance(mode,str) and mode in LIMITS,'Unknown mode')
    require(support is None or (repo is not None and mode=='exhaustive' and isinstance(support,list)),
            'Use --support with exhaustive and --repo')
    width = 2 if width is None else width
    size = 12 if size is None else size
    require(type(size) is int and size>0, 'Expected positive batch size')
    require(isinstance(plan,dict) and isinstance(plan.get('audit'),dict),'Expected an operation map')
    plan = deepcopy(plan)
    cap = plan.get('budget')
    if 'budget' in plan:
        del plan['budget']
        require(type(cap) is int and cap>=0,'Invalid map budget')
    state = audit.start(plan,0,width)
    if cap is not None:
        plan['budget']=cap
    if limit is None:
        limit = LIMITS[mode]
        if cap is not None:
            limit = cap if limit is None else min(limit,cap)
    require(limit is None or (type(limit) is int and limit>=0 and (cap is None or limit<=cap)),
            'Invalid limit or exceeds map budget')
    require(mode!='quick' or limit==0,'Quick is a self-check')
    if project is not None:
        backlog.validate_project(project)
    if sources is not None:
        evidence.validate(sources,plan['audit']['revision'])
    if reuse is not None:
        audit.audit(reuse,export=True)
        require(plan==reuse['plan'] and mode!='quick','Reuse requires identical map')
        history = state['history']
        for item in reuse['history']:
            job = item['job']
            if job['role']!='practice':
                break
            require('unavailable' not in item['reply'] and job['number']==len(history)+1,
                    'Expected completed practice prefix')
            history.append(deepcopy(item))
        areas = [a for item in history for a in item['job']['areas']]
        require(sorted(areas)==sorted(' '.join(DOMAINS).split()),'Incomplete practice prefix')
        require(limit is None or limit>=len(history),'Budget includes reused assignments')
        state['round']=max(i['job']['round'] for i in history)
    if mode=='exhaustive':
        # Validate the object inventory even with a zero assignment budget.
        list(expected.targets(plan))
        state['objectCoverage'] = True
    if repo is not None:
        require(mode in ('deep','full','exhaustive'),'Inventory requires deep, full or exhaustive')
        state['inventoryCheck']=survey.collect(repo,plan['audit']['revision'],
                                               audit.mapped_paths(plan).values(),plan=plan,boundaries=boundaries)
    queue, keys = queues(plan,mode,size,critical or [],limit,reuse is not None,
                        state.get('inventoryCheck',{}).get('shared',[]))
    state.update(format=FORMAT,mode=mode,limit=limit,queue=queue,batchSize=size,critical=keys,
                 project=project,sources=sources,phase='search',paused=False,
                 reused=len(state['history']),initial=len(queue),samples=[],remaining=limit)
    # Freeze the review policy at creation. Replaying an older checkpoint
    # must not add a challenge to an answer its reviewer never received.
    if project is not None and mode in ('deep','full','exhaustive'):
        state['reviewActions']=True
    if repo is not None:
        if mode=='exhaustive':
            plan_depth=depth.collect(repo,plan['audit']['revision'],audit.mapped_paths(plan),support or [])
            state['depthPlan']=plan_depth
            state['discoverPromises']=True
            queue.extend(depth.assignments(plan_depth['probes'],size))
            state['initial']=len(queue)
        links=survey.contracts(state)
        if links:
            # Piggyback on the API overview, then batch the remaining dependencies.
            overview=next((t for t in queue if 'API' in t.get('areas',[])),None)
            if overview:
                overview['contracts']=links[:size]
                links=links[size:]
            queue.extend(dict(role='practice',intent='materials',areas=['API'],contracts=part)
                         for part in chunks(links,size))
            state['initial']=len(queue)
    expected.set_mandates(state, mandates)
    return state


def attach_flows(state,document,continuation):
    require(state['mode'] in ('deep','full','exhaustive'),
            'Use business maps in deep, full or exhaustive sessions')
    tasks=list(operations.assignments(state['plan'],document,state['batchSize']))
    if 'depthPlan' in state:
        for f in document['flows']:
            if 'evidence' in f:
                for at in [f['source']]+[row['at'] for row in f['evidence']]:
                    depth.location(at,state['depthPlan']['bounds'])
    if 'flows' in state:
        previous=state['flows']['flows']
        require(continuation and document['flows'][:len(previous)]==previous and len(tasks)>len(previous),
                'Append new operations without changing prior ones')
        known={f['id'] for f in previous}
        tasks=[t for t in tasks if t['flow']['id'] not in known]
    high={k for t in tasks if t['flow']['risk']=='high' for k in t['flow']['paths']}
    mapped=audit.mapped_paths(state['plan'])
    state['flows']=deepcopy(document)
    state['critical']=list(dict.fromkeys(state['critical']+[k for k in mapped if k in high]))
    if continuation:
        require(state['phase']=='done' and state['status']=='stopped' and not state.get('deferred'),
                'Finish the existing program before adding a business map')
        # Reuse blind path reviews, never a previous conclusion about a new scenario.
        counts=blind_counts(state)
        for minimum in (1,2):
            outstanding=[mapped[k] for k in state['critical'] if counts[k]<minimum]
            tasks.extend(dict(role='trace',intent='independent',paths=g)
                         for g in chunks(outstanding,state['batchSize']))
        state['queue']=tasks
        state['phase']='scenarios'
    else:
        first=[j for j in state['queue'] if j['intent']=='overview']
        materials=[j for j in state['queue'] if j['intent'] in ('materials','probe')]
        ordered=survey.ordered(mapped.values(),state['critical'])
        paths=traces(ordered,set(state['critical']),state['batchSize'],
                     state.get('inventoryCheck',{}).get('shared',[]))
        # Do not let a long list of scenarios consume every path assignment.
        state['queue']=first
        for i in range(max(len(tasks),len(paths),len(materials))):
            for group in (tasks,paths,materials):
                if i<len(group):
                    state['queue'].append(group[i])
        state['initial']=len(state['queue'])


def add_promises(state):
    # Consume only new observations at a wave boundary. Never mutate prior jobs.
    if not state.get('discoverPromises'):
        return []
    offset=state.get('promiseCursor',0)
    cards=[card for item in state['history'][offset:] for card in item['reply'].get('invariants',[])
           if 'promise' in card]
    state['promiseCursor']=len(state['history'])
    if not cards:
        return []
    paths=audit.mapped_paths(state['plan'])
    previous=state.get('flows',{}).get('flows',[])
    existing={f['id']:f for f in previous}
    new=[]
    already=set(state.get('promiseSignatures',[]))
    for card in cards:
        card={k:v for k,v in card.items() if k!='resolves'}
        signature=fingerprint(dict(card,paths=sorted(card['paths']),traits=sorted(card['traits']),
                                   evidence=sorted(card['evidence'],key=lambda row:row['at'])))
        if signature in already:
            continue
        already.add(signature)
        flow=invariants.operation(card,paths,state['critical'])
        key=flow['id']
        if key in existing:
            require(existing[key]==flow,'Invariant ID conflict')
            continue
        existing[key]=flow
        new.append(flow)
    state['promiseSignatures']=sorted(already)
    if not new:
        return []
    state['flows']=operations.compile_map(state['plan'],previous+new)
    high={k for f in new if f['risk']=='high' for k in f['paths']}
    promoted=[k for k in paths if k in high and k not in state['critical']]
    state['critical'].extend(promoted)
    tasks=[dict(role='trace',intent='scenario',flow=f,scenarios=operations.scenarios(f),
                paths=[paths[k] for k in f['paths']])
           for f in sorted(new,key=lambda f:('high','medium','low').index(f['risk']))]
    # After the normal gap wave there is no automatic blind-review pass left.
    if promoted and state['phase'] not in ('interim','scenarios'):
        counts=blind_counts(state)
        for minimum in (1,2):
            pending=[paths[k] for k in promoted if counts[k]<minimum]
            tasks.extend(dict(role='trace',intent='independent',paths=g)
                         for g in chunks(pending,state['batchSize']))
    return tasks


def unconfirmed_paths(paths):
    # Discovery supplies a path address. Only the operation carries a
    # reviewer's declaration, whose accuracy still needs independent review.
    return [path['key'] for path in paths.values()
            if not path.get('context',{}).get('source')]


def search_reserve(slots,known=0):
    # Keep one slot for possible findings until only the last slot remains.
    return max(known,1) if slots>1 else known


def initial_waves(total,width,available,known=0):
    if available is None:
        return (total+width-1)//width
    # Keep existing verification work reserved; assume no new findings.
    waves=0
    while total and available>known:
        count=min(width,total,available-search_reserve(available,known))
        total-=count
        available-=count
        waves+=1
    return waves


def preview(state, boundaries=None):
    counts=Counter(t['intent'] for t in state['queue'])
    limit=state['limit']
    available=None if limit is None else limit-state['reused']
    known=0
    if state['reused'] and available:
        _,data=review_inputs(state)
        # As in advance(), sample on a copy so preview does not select checks.
        known=len(verification(dict(state),data[0]))
    sources={}
    if 'depthPlan' in state and 'flows' in state:
        sources['flowSources']=flow_sources.check_map(state['flows'],state['depthPlan']['bounds'])
    plan=state['plan']
    paths=audit.mapped_paths(plan)
    if state['mode'] in ('deep','full','exhaustive'):
        sources.update(continuity.map_warnings(plan, paths))
        sources['unconfirmed']=unconfirmed_paths(paths)
        sources['mapReview']=dict(
            empty=not paths, boundaries=boundaries,
            grouped=[i for i,op in enumerate(plan['audit']['operations'],1) if len(op['entries'])>1],
            excludedEntries=sum(len(item['entries']) for item in plan.get('excluded',[])),
            guidance='Even with empty unconfirmed, trace dispatch branches and incoming handlers to effects. '
                     'With --repo, locations show same-line references only. Check grouped operations and '
                     'exclusions against independent sources. Add distinct effects to audit.operations '
                     'with source, effect, risk and reason. Empty hints cannot establish completeness.',
            guidanceRu='Даже при пустом unconfirmed проследите ветки диспетчера и входящие события до эффекта. '
                       'С --repo в locations видны только совпадения строк. По независимым источникам сверьте '
                       'группы grouped и исключения. Для отдельных эффектов дополните audit.operations с source, '
                       'effect, risk и reason. Пустой список подсказок не доказывает полноту.')
    if state.get('objectCoverage'):
        sources['expected'] = expected.ledger(state)
    if 'mandates' in state:
        sources['mandates'] = expected.mandate_coverage(state)
    return dict(**sources,inventoryCheck=state.get('inventoryCheck'),findingLimit=None,
                depth=depth.preview(state['depthPlan']) if 'depthPlan' in state else None,
                available=available,scenarios=state.get('flows',{}).get('scenarios',0),
                initialOverflow=0 if limit is None else max(0,state['initial']-available),
                initialWaves=initial_waves(state['initial'],state['width'],available,known),
                mode=state['mode'],revision=state['plan']['audit']['revision'],
                paths=len(paths),critical=state['critical'],
                reused=state['reused'],initial=dict(counts),initialTotal=state['initial'],
                width=state['width'],limit=state['limit'],batchSize=state['batchSize'],
                additional='coverage follow-up and verification depend on evidence')


def identities(row):
    return [(audit.subject_key(row['scope'],row['target'],path),row['id']) for path in row['paths'] or [None]]


def sample_decision(row,verdict):
    row.update(decision=verdict.get('decision','pending'),
               verification=verdict.get('source','Ожидается независимая проверка PASS'))
    if row['decision']!='confirmed':
        row.update(status='UNKNOWN',category='question',nextCheck=row['verification'])


def evaluated(state, data, rules):
    rows,profiles,notes,decisions = data
    rows=deepcopy(rows)
    for row in rows:
        saved=state.get('boundPartitions',{}).get(row['key'])
        require(saved is None or saved==row['paths'],'Linked observation changed paths')
    outcomes=defaultdict(set)
    claims=defaultdict(list)
    for row in rows:
        if row['status'] in ('PASS','FAIL','N/A'):
            for key in identities(row):
                outcomes[key].add(row['status'])
                claims[key].append(row)
    # Only evidence-backed partitions may separate conflicting observations.
    # A local label or a different phrasing cannot settle a disagreement.
    groups=state.get('guarantees',[])
    bound={key:i for i,g in enumerate(groups) for key in g['checks']}
    peers=defaultdict(set)
    disagreements=set()
    for row in rows:
        if row['key'] in bound:
            row['guarantee']=groups[bound[row['key']]]
    for key,values in outcomes.items():
        if len(values)<2:
            continue
        for a in claims[key]:
            for b in claims[key]:
                if a['status']==b['status']:
                    continue
                if 'N/A' not in (a['status'],b['status']):
                    if 'guarantee' in a and 'guarantee' in b:
                        if bound[a['key']]!=bound[b['key']]:
                            continue
                    elif (a.get('flow') and b.get('flow') and a['flow']!=b['flow']
                          and a['target']!=b['target']):
                        continue
                peers[a['key']].add(b['key'])
                disagreements.add(key)
    # A confirmed guarantee may span several callers. A different entry point
    # cannot hide a contradiction on that same guarantee and rule.
    cross=defaultdict(list)
    for row in rows:
        if row['key'] in bound and row['status'] in ('PASS','FAIL','N/A'):
            cross[bound[row['key']],row['id']].append(row)
    for key,group in cross.items():
        for a in group:
            for b in group:
                if a['status']!=b['status'] and b['key'] not in peers.get(a['key'],()):
                    peers[a['key']].add(b['key'])
                    disagreements.add(('guarantee',key))
    windows,affected=audit.window_conflicts(state,rules)
    profiles_in_dispute, facts_in_dispute = audit.profile_conflicts(state, rules)
    # An explicit exclusion can conflict with a known obligation even when the
    # first reviewer never issued a verdict on that rule. Retain both sources.
    excluded={k for k,v in outcomes.items() if 'N/A' in v}
    disputes=defaultdict(list)
    if excluded:
        references=[s['source'] for i in state['history'] for s in i['reply'].get('subjects',[])
                    for _ in s.get('paths',[]) or [None]]
        mapped=audit.mapped_paths(state['plan'])
        for n,((scope,target,paths),levels) in enumerate(profiles):
            obj=audit.subject_key(scope,target,paths[0] if paths else None)
            for key,level in levels.items():
                if (obj,key) not in excluded or level['level'] not in ('must','should'):
                    continue
                # The rule can apply at the parent operation and still be
                # outside this exact path. A concrete promise takes precedence.
                if 'obligation' not in level and all('exclusion' in r for r in claims[obj,key]):
                    continue
                source=(references[n] if n<len(references) else
                        mapped[paths[0]].get('context',{}).get('source','Карта операций'))
                disputes[obj,key].append(dict(level=level['level'],source=source))
    # The same event mismatch can also account for a disputed N/A.
    other_disputes=disputes.keys()-affected.keys()-facts_in_dispute.keys()
    disagreements.update(other_disputes)
    for row in rows:
        issues = [index[k] for index in (affected, facts_in_dispute)
                  for k in identities(row) if k in index]
        conflict = row['key'] in peers or any(k in disputes for k in identities(row))
        if issues and row['status'] in ('PASS','FAIL','N/A'):
            conflict=True
        reported_status=row['status']
        sample_key=row['key']
        if sample_key not in state['samples']:
            sample_key=row.get('originalCheck',sample_key)
        if 'pendingObligations' in row:
            # The verdict belongs to the original observation, including a
            # sampled PASS subsequently split across several paths.
            if sample_key in decisions:
                row['independentReview']=decisions[sample_key]
            continue
        if sample_key in state['samples']:
            sample_decision(row,decisions.get(sample_key,{}))
        if conflict:
            if row['category'] in audit.ACTION:
                row['withheldWork'] = audit.same_work(row)[2]
                row['withheldEffect'] = fingerprint(audit.action_identity(row))
            refs=[ref for k in identities(row) for ref in disputes.get(k,[])]
            related=sorted(peers[row['key']])
            reason='Сверить границы объекта и противоречивые результаты'
            if refs:
                row['applicabilitySources']=refs
                reason=('Сверить исключение N/A с профилем, в котором правило применимо. '
                        + ' · '.join(dict.fromkeys(ref['source'] for ref in refs)))
            if issues:
                evidence=[s for issue in issues for s in issue['sources']]
                row['applicabilitySources']=refs+evidence
                reason=(reason+' · ' if refs or related else '')+' · '.join(dict.fromkeys(i['nextCheck'] for i in issues))
                reason+=' · '+' · '.join(sorted({s.get('eventSource',s['source']) for s in evidence}))
            if related:
                row['relatedChecks']=related
                reason+=' · '+', '.join(related)
            if sample_key in decisions:
                review=decisions[sample_key]
                row['independentReview']=review
                if 'rootCause' in review:
                    row['rootCause']=review['rootCause']
                reason+=f" · Независимая сверка ({review['decision']}) · {review['source']}"
            row.update(status='UNKNOWN',reportedStatus=reported_status,category='question',
                       decision='disputed',verification=reason,nextCheck=reason)
            for name in audit.DETAILS.split():
                row.pop(name,None)
    report=audit.summarize(state,rules,(rows,profiles,notes,decisions))
    touched={p for r in rows if r['scope']=='operation' and audit.attempted_check(r) for p in r['paths']}
    report['started']=len(touched)
    report['untouched']=[p for p in audit.mapped_paths(state['plan']) if p not in touched]
    attempted={k for r in rows if audit.attempted_check(r) for k in identities(r)}
    report['unattempted']=[g for g in report['gaps'] if identities(g)[0] not in attempted]
    if state.get('objectCoverage'):
        report['expected'] = expected.ledger(state, rows, profiles, window_disputes=affected,
                                             profile_disputes=facts_in_dispute)
    if groups:
        report['guarantees']=groups
        report['guaranteeCoverage']=guarantees.coverage(groups,rows)
    if windows:
        report['windowConflicts']=windows
    if profiles_in_dispute:
        report['profileConflicts'] = profiles_in_dispute
    report['conflicts']=len(disagreements)+len(windows)+len(profiles_in_dispute)
    report['applicabilityConflicts']=len(other_disputes)+len(windows)+len(profiles_in_dispute)
    return report


def follow_up(state,report):
    """One bounded second pass. Never infer coverage from an assignment."""
    paths=audit.mapped_paths(state['plan'])
    by_path=defaultdict(list)
    by_area=defaultdict(list)
    # Hand off source locations and facts, never a prior verdict or proposed fix.
    context={}
    history=state['history']
    if state['phase']=='scenario-gaps':
        history=reversed(history)
    for item in history:
        for subject in item['reply'].get('subjects',[]):
            for path in subject.get('paths',[]) or [None]:
                key=(path,subject['scope'],subject['target'].strip())
                base=context.setdefault(key,{name:subject[name] for name in
                    ('source','facts','events','eventSource','complete') if name in subject})
                for obj in subject.get('obligations',[]):
                    if obj not in base.setdefault('obligations',[]):
                        base['obligations'].append(obj)
    if state['phase']=='follow-up':
        pending=set(survey.coverage(state)['open'])
        links=[r for r in survey.contracts(state) if r['file'] in pending]
        for part in chunks(links,state['batchSize']):
            yield dict(role='practice',intent='materials',areas=['API'],contracts=part)
    undecided=set(report['untouched'])
    if state['phase']=='follow-up' and 'depthPlan' in state:
        progress=depth.coverage(state)
        undecided.update(progress['open'])
        if state.get('discoverPromises'):
            undecided.update(invariants.review(state)['open'])
        yield from depth.assignments(progress['openProbes'],state['batchSize'])
    if state['phase']=='follow-up':
        # A disputed verdict has already had a separate review. Preserve the dispute.
        reviewed={p for record in state['history'] for subject in record['reply'].get('subjects',[])
                  if subject['scope']=='operation' and any(c['status'] in ('PASS','FAIL')
                  for c in subject['checks']) for p in subject.get('paths',[])}
        undecided.update(paths.keys()-reviewed)
        if 'depthPlan' in state:
            # Blind retries already request the full chain. Explicit rule gaps below
            # still receive a targeted assignment without disclosing them to blind jobs.
            undecided.difference_update(missing_reviews(state))
    for p in survey.ordered([paths[k] for k in paths if k in undecided],state['critical']):
        by_path[p['key']]
    gaps = {identities(g)[0]: g for g in report['unattempted']}
    if 'expected' in report:
        for gap in expected.outstanding(report['expected']):
            # A later scenario can introduce a path obligation after the
            # initial follow-up. Do not repeat the entire object checklist.
            if state['phase'] != 'follow-up' and not (gap['paths'] and 'obligation' in gap):
                continue
            key = identities(gap)[0]
            if key not in gaps or ('obligation' in gap and 'obligation' not in gaps[key]):
                gaps[key] = gap
    targeted = {g['id'] for g in gaps.values()}
    for gap in gaps.values():
        if gap['paths']:
            by_path[gap['paths'][0]].append(gap)
        else:
            by_area[audit.prefix(gap['id'])].append(gap)
    for r in report['rules']:
        if r['status']=='SKIPPED' and r['id'] not in targeted:
            by_area[audit.prefix(r['id'])].append(dict(id=r['id']))
    for area in report['areas']:
        if not area['overview']:
            by_area[area['code']]
    # A targeted gap check has prior context. It cannot act as a blind second view.
    counts=blind_counts(state)
    for required in (1,2):
        missing=[paths[k] for k in state['critical'] if counts[k]<required]
        for group in chunks(missing,state['batchSize']):
            yield dict(role='trace',intent='independent',paths=group)
    for group in chunks(list(by_path),state['batchSize']):
        # Pack whole inputs. A repeated rule on similar paths can share a review,
        # but each input still needs its own evidence.
        batch, focus = [], []
        for key in group:
            if batch and len(focus)+len(by_path[key])>96:
                yield focused('trace',batch,focus,context)
                batch, focus = [], []
            # A trace may answer a given (path, rule) only once per job.
            # Keep separate assignments when two scopes require the same rule.
            while len({r['id'] for r in by_path[key]}) < len(by_path[key]):
                unique={r['id']:r for r in by_path[key]}
                yield focused('trace',[paths[key]],list(unique.values()),context)
                by_path[key]=[r for r in by_path[key] if r is not unique[r['id']]]
            batch.append(paths[key])
            focus.extend(by_path[key])
        yield focused('trace',batch,focus,context)
    # Keep each domain's questions together, without issuing a job per small domain.
    areas, focus = [], []
    for area, questions in by_area.items():
        for part in chunks(questions,64) or [[]]:
            if areas and len(focus)+len(part)>64:
                yield focused('practice',areas,focus,context)
                areas, focus = [], []
            areas.append(area)
            focus.extend(part)
    if areas:
        yield focused('practice',areas,focus,context)


def focused(role,group,focus,context):
    subjects=[]
    for gap in focus:
        for path in gap.get('paths',[]) or [None]:
            key=(path,gap.get('scope'),gap.get('target'))
            if key in context:
                ref=dict(path=path,scope=key[1],target=key[2],**context[key])
                if ref not in subjects:
                    subjects.append(ref)
    task=dict(role=role,intent='follow-up',focus=focus,contexts=subjects)
    task['paths' if role=='trace' else 'areas']=group
    return task


def blind_counts(state):
    reviews=Counter()
    required=depth.requirements(state) if 'depthPlan' in state else {}
    for item in state['history']:
        if item['job'].get('intent') in ('trace','independent'):
            job,reply=item['job'],item['reply']
            keys={key for s in reply.get('subjects',[]) for key in s['paths']
                  if s['scope']=='operation' and
                  any(c['status'] in ('PASS','FAIL') for c in s['checks'])}
            if 'depth' in job:
                keys.intersection_update(depth.complete_in_job(required,reply))
            reviews.update(keys)
    return reviews


def missing_reviews(state):
    reviews=blind_counts(state)
    return [key for key in state['critical'] if reviews[key]<2]


def unresolved(state):
    replaced={i['job']['retryOf'] for i in state['history'] if 'retryOf' in i['job']}
    return [i for i in state['history'] if 'unavailable' in i['reply']
            and i['job']['number'] not in replaced]


def late_focus(state, row, replacement=None, *, linked=False):
    """Only an explicit later declaration for this exact subject can support a replacement."""
    pending = row.get('pendingObligations', [])
    require(row.get('reportedAction') and row.get('reportedStatus') == 'FAIL' and pending,
            'Expected a suspended failure with a late obligation')
    require(linked or ('flow' not in row and not any(row['key'] in g['checks'] for g in state.get('guarantees', []))),
            'Inspect scenario and guarantee links with revise --coverage '+row['key'])
    promise = {k:pending[0][k] for k in ('id', 'source', 'promise')}
    paths = row['paths'] or [None]
    require(pending == [dict(promise, path=p) for p in paths],
            'Partial or mixed obligation. Keep the whole finding on hold')
    start = int(row['key'][1:].split('.')[0])
    end = int(replacement[1:].split('.')[0]) if replacement else None
    declared, inputs = set(), {}
    for item in state['history']:
        number = item['job']['number']
        if number < start or (end is not None and number > end):
            continue
        for subject in item['reply'].get('subjects', []):
            if subject['scope'] != row['scope'] or subject['target'].strip() != row['target']:
                continue
            sample = subject.get('paths') or [None]
            if number > start and promise in subject.get('obligations', []):
                declared.update(sample)
            if number in (start, end) and sample == paths:
                # The rendered profile only retains facts used by the selector.
                inputs[number] = {k:subject[k] for k in
                                  ('source','facts','events','eventSource','complete') if k in subject}
    require(declared.issuperset(paths), 'Missing later obligation on this target and every path')
    require(start in inputs and (end is None or inputs[start] == inputs.get(end)),
            'Different input conditions. Keep the original hold')
    focus = {k:row[k] for k in ('scope','target','paths','id','aspect') if k in row}
    return dict(focus, obligation=promise), inputs[start]


def bound_findings(rows, focus):
    """Use the same pre-projection evidence for recovery and its preview."""
    return [r['key'] for r in rows if r['status'] in ('PASS','FAIL','N/A')
            and r.get('aspect') == focus.get('aspect')
            and all(r.get(k) == v for k,v in focus.items())]


def revisit_obligations(state, rows, keys):
    require(state['status']=='stopped' and not state['jobs'] and not state.get('deferred')
            and not unresolved(state), 'Finish the queue and retry unavailable assignments first')
    by_key = {r['key']:r for r in rows}
    require(strings(keys) and set(keys) <= by_key.keys(), 'Select suspended observation keys')
    paths = audit.mapped_paths(state['plan'])
    for key in keys:
        focus, inputs = late_focus(state, by_key[key], linked=True)
        require(not bound_findings(rows, focus),
                'Bound check already exists. Inspect remaining holds with revise --coverage '+key)
        group = [paths[p] for p in focus['paths']]
        role = 'trace' if group else 'practice'
        if 'flow' in by_key[key]:
            focus['flow'] = next(f for f in state['flows']['flows'] if f['id']==by_key[key]['flow'])
        for g in state.get('guarantees', []):
            if key in g['checks']:
                focus['guarantee'] = {k:v for k,v in g.items() if k!='checks'}
        context = {(p, focus['scope'], focus['target']):inputs for p in focus['paths'] or [None]}
        state['queue'].append(focused(role, group or [audit.prefix(focus['id'])], [focus], context))
    state['phase'] = 'recovery'


def revisit_depth(state,data):
    require('depthPlan' in state and state['phase']=='done' and not state.get('deferred')
            and not state['jobs'],'Finish the exhaustive repository queue before revisiting depth')
    queue, _ = depth_jobs(state, data, depth.coverage(state))
    require(queue,'No outstanding depth assignments')
    state['queue']=queue
    state['phase']='recovery'


def depth_jobs(state, data, progress):
    # The selector is shared by manual replay, export and automatic continuation.
    size=state['batchSize']
    paths=audit.mapped_paths(state['plan'])
    counts=blind_counts(state)
    queue=[]
    for minimum in (1,2):
        pending=[paths[k] for k in state['critical'] if counts[k]<minimum]
        queue.extend(dict(role='trace',intent='independent',paths=g) for g in chunks(pending,size))
    blind={k for k in state['critical'] if counts[k]<2}
    incomplete=set(progress['open'])
    work=dict(stages={k:[v['missing'],v['conflicts']] for k,v in progress['paths'].items() if k in incomplete},
              blind={k:2-counts[k] for k in blind},
              probes=[p['key'] for p in progress['openProbes']])
    if state.get('discoverPromises'):
        work['promises']=invariants.review(state)['open']
        incomplete.update(work['promises'])
        attempted={p for row in data[0] if row['scope']=='operation' and audit.attempted_check(row)
                   for p in row['paths']}
        work['untouched']=sorted(paths.keys()-attempted)
        incomplete.update(work['untouched'])
    gaps=[paths[k] for k in paths if k in incomplete and k not in blind]
    queue.extend(dict(role='trace',intent='follow-up',paths=g) for g in chunks(gaps,size))
    queue.extend(depth.assignments(progress['openProbes'],size))
    if state.get('discoverPromises'):
        extra=recheck.coverage(state,*data[:2])
        work['questions']=sorted(extra['open'])
        existing={p['key']:job for job in queue if job['intent']=='follow-up' for p in job['paths']}
        for task in recheck.jobs(state,dict(untouched=[],invariantCoverage={'open':[]}),paths,extra):
            for q in task['recheck']:
                k=q['path']
                if k not in existing:
                    existing[k]=dict(role='trace',intent='follow-up',paths=[paths[k]])
                    queue.append(existing[k])
                existing[k].setdefault('recheck',[]).append(q)
    return queue, work


def revisit_scenarios(state, data, rules):
    require(state['mode']=='exhaustive' and 'flows' in state and state['phase']=='done'
            and not state['jobs'] and not state.get('deferred') and not unresolved(state),
            'Finish the exhaustive queue and retry unavailable work first')
    # A result with linked checks already has evidence. Never replace it through
    # last-write-wins replay. Only a standalone question is safe to supersede.
    details=operations.coverage(state,evaluated(state,data,rules))
    queue=scenario_jobs(state,details)
    require(queue,'No standalone scenario questions')
    state['queue']=queue
    state['phase']='recovery'


def scenario_jobs(state, details):
    queue=[]
    pending=defaultdict(dict)
    for row in details['results']:
        if 'nextCheck' in row and not row['refs']:
            pending[row['flow']][row['case']]=row['nextCheck']
    if not pending:
        return []
    for task in operations.assignments(state['plan'],state['flows'],state['batchSize']):
        focus=pending.get(task['flow']['id'])
        if focus:
            selected=[c for c in task['scenarios'] if c['id'] in focus]
            queue.append(dict(task,scenarios=selected,resumeCases=focus))
    return queue


def continuation(state, data, rules, report=None):
    """Plan only explicit recovery work. Never change coverage or issue a job on export."""
    policy = state.get('autoContinue', {})
    seen = policy.get('seen', [])
    commands, missing, queue = [], [], []
    work = {}
    remaining = state['remaining']
    if state['status'] in ('paused', 'waiting'):
        reason = state['status']
        if state['paused']:
            commands.append('program --resume')
    elif state['status']=='limited' or (remaining==0 and report is None):
        reason = 'budgetExhausted'
    elif unresolved(state):
        reason = 'unavailable'
        commands.append('program --retry-unavailable')
    elif state['mode'] != 'exhaustive':
        reason = 'noEligibleWork'
    else:
        if 'depthPlan' in state:
            progress = report['depthCoverage'] if report is not None else depth.coverage(state)
            tasks, work = depth_jobs(state, data, progress)
            if tasks:
                commands.append('program --revisit-depth')
                queue.extend(tasks)
        else:
            missing.append('repoAtStart')
        if 'flows' in state:
            details = (report['scenarioCoverage'] if report is not None else
                       operations.coverage(state, evaluated(state, data, rules)))
            tasks = scenario_jobs(state, details)
            if tasks:
                commands.append('program --revisit-scenarios')
                queue.extend(tasks)
                work['cases'] = sorted((t['flow']['id'], k) for t in tasks for k in t['resumeCases'])
        elif not state.get('discoverPromises') or invariants.review(state)['open']:
            missing.append('confirmedFlows')
        # Compare evidence gaps, not job tokens, changing prose or assignment numbers.
        # A repeated frontier also terminates cycles longer than one pass.
        if not queue:
            reason = 'noEligibleWork'
        elif not policy:
            reason = 'manual'
        elif fingerprint(work) in seen:
            reason = 'noProgress'
        elif len(seen)>=policy['limit']:
            reason = 'passLimit'
        else:
            reason = 'eligible'
    # With the last slot spent exactly at queue end, only suggest a larger
    # budget if the existing recovery selectors actually found something.
    if state['status']=='stopped' and remaining==0 and commands:
        reason, commands, missing, queue = 'budgetExhausted', [], [], []
    if reason == 'budgetExhausted':
        cap = state['plan'].get('budget')
        if cap is None or state['limit'] < cap:
            commands.append('program --extend 1')
        else:
            missing.append('mapBudget')
    if report is not None and report['completion']=='COMPLETE' and not queue:
        reason, commands, missing = 'covered', [], []
    info = dict(stopReason=reason, commands=commands, missingPrerequisites=missing,
                passes=len(seen), passLimit=policy.get('limit'), remaining=remaining)
    return info, queue, fingerprint(work)


def retry_unavailable(state):
    require(state['phase']=='done' and not state['jobs'],'Finish the current queue before retrying')
    require(not state.get('deferred'),'Extend the limited queue first')
    failed=unresolved(state)
    require(failed,'No unavailable assignments')
    for item in failed:
        job=item['job']
        task={key:job[key] for key in ('role','intent','areas','paths','focus','contexts','claims','flow','scenarios','contracts','probes','recheck','resumeCases') if key in job}
        state['queue'].append(dict(task,retryOf=job['number']))
    state['phase']='recovery'


def verification(state,rows):
    seen={c['key'] for i in state['history'] for c in i['job'].get('claims',[])}
    claims=[r for r in rows if audit.needs_check(r) and r['key'] not in seen]
    claims.sort(key=lambda r:r['priority'])
    if state['mode'] in ('deep','full','exhaustive'):
        candidates=[r for r in rows if r['status']=='PASS' and not audit.needs_check(r)]
        # Stable stratified sample, one per represented domain.
        chosen={}
        sampled={audit.prefix(r['id']) for r in rows if r['key'] in state['samples']}
        for row in sorted(candidates,key=fingerprint):
            if audit.prefix(row['id']) not in sampled:
                chosen.setdefault(audit.prefix(row['id']),row)
        # Ask about every part of a selected observation. Each returned
        # verdict remains independent. A prior unsplit verdict covers all.
        selected={r.get('originalCheck',r['key']) for r in chosen.values()}
        chosen_keys=[r['key'] for r in candidates if r.get('originalCheck',r['key']) in selected]
        state['samples']=list(dict.fromkeys(state['samples']+chosen_keys))
        claims.extend(r for r in rows if r['key'] in state['samples'] and r['key'] not in seen)
    return [dict(role='verify',intent='verify',claims=part) for part in chunks(claims,10)]


def review_profile(project):
    return {k:v for k,v in (project or {}).items()
            if k in ('stage','constraints','evidence','asOf')}


def context(state,task):
    job=dict(task)
    if state.get('objectCoverage') and task['intent']=='overview':
        job['targets']=[dict(scope=s,target=n) for s,n in expected.targets(state['plan'])]
    lens={'trace':'forward','independent':'reverse','follow-up':'gap','materials':'gap'}.get(task['intent'])
    if task['intent']=='scenario' and (task['flow']['risk']=='high' or
            set(task['flow']['paths']).intersection(state['critical'])):
        lens='reverse'
    if lens:
        job.update(lens=lens,direction=survey.LENSES[lens])
    if task['intent']=='scenario' and (state.get('discoverPromises') or
                                        invariants.needs_handoff_check(task['flow'])):
        job['guidance']=invariants.guidance(task['flow'])
    if task['role']=='trace':
        if 'depthPlan' in state and task['intent']!='scenario':
            if state.get('discoverPromises') and task['intent'] in ('trace','independent','follow-up'):
                job['discover']=list(operations.TRAITS)
                if task['intent']=='follow-up':
                    coverage=invariants.review(state)
                    pending=set(coverage['open'])
                    job['missingPromises']=[p['key'] for p in task['paths'] if p['key'] in pending]
                    job['questions']={k:list(dict.fromkeys(c['unknown'] for c in coverage['unknown'][k]))
                                      for k in job['missingPromises'] if k in coverage['unknown']}
            targets=state['depthPlan']['targets']
            job['depth']={p['key']:dict(targets[p['key']]) for p in task['paths']}
            progress=depth.coverage(state,job['depth'])
            for key,request in job['depth'].items():
                request['required']=progress[key]['required']
                if task['intent']=='follow-up':
                    request['focus']=progress[key]['missing']+progress[key]['conflicts']
        groups=state.get('inventoryCheck',{}).get('shared',[])
        relevant=survey.annotations(groups,[p['key'] for p in task['paths']])
        if relevant:
            job['shared']=relevant
    if state['project']:
        job['profile']=review_profile(state['project'])
    if state['sources'] and task['role']=='practice' and task['intent']=='overview':
        job['sources']=state['sources']['sources']
    return job


def advance(state,data,rules):
    limit=state['limit']
    while not state['jobs'] and not state['paused'] and state['phase']!='done':
        slots=None if limit is None else limit-len(state['history'])
        phase=state['phase']
        # Generated scenarios can share the phase of an earlier verification.
        verifying=bool(state['queue']) and state['queue'][0]['role']=='verify'
        if not verifying and slots is not None:
            # Reserve enough slots for currently known important findings.
            reserve=search_reserve(slots,len(verification(dict(state),data[0])))
            if slots<=reserve and reserve and state['queue']:
                state['deferredPhase']=phase
                state['deferred']=state['queue']
                state['queue']=[]
        if state['queue']:
            if slots==0:
                break
            count=min(state['width'],len(state['queue']))
            if slots is not None:
                count=min(count, slots if verifying else slots-reserve)
            state['round']+=1
            for _ in range(count):
                issue(state,**context(state,state['queue'].pop(0)))
            break
        if phase!='search' and not state.get('deferred'):
            new=add_promises(state)
            if new:
                state['queue']=new
                continue
        if phase=='search' and state['mode']=='exhaustive' and not state.get('deferred'):
            # Verify high-impact claims before the potentially long tail of coverage.
            state['phase']='interim'
            state['queue']=verification(state,data[0])
        elif phase in ('search','interim') and state['mode'] in ('deep','full','exhaustive') and not state.get('deferred'):
            state['phase']='follow-up'
            state['queue']=list(follow_up(state,evaluated(state,data,rules)))
        elif phase=='scenarios' and not state.get('deferred'):
            # A late map may reveal new obligations, even in a completed audit.
            # Exhaustive also recovers prior missed pairs without restarting practice reviews.
            state['phase']='scenario-gaps'
            report=evaluated(state,data,rules)
            selected=(set(audit.mapped_paths(state['plan'])) if state['mode']=='exhaustive'
                      else {p for flow in state['flows']['flows'] for p in flow['paths']})
            report['unattempted']=[g for g in report['unattempted'] if selected.intersection(g['paths'])]
            report['untouched']=[p for p in report['untouched'] if p in selected]
            report['areas'],report['rules']=[],[]
            state['queue']=sorted(follow_up(state,report),key=lambda t:t['intent']=='independent')
        elif (state.get('discoverPromises') and phase in ('follow-up','scenario-gaps')
              and not state.get('deferred')):
            state['phase']='clarify'
            report=evaluated(state,data,rules)
            report['invariantCoverage']=invariants.review(state)
            state['queue']=list(recheck.jobs(state,report,audit.mapped_paths(state['plan']),
                                              recheck.coverage(state,*data[:2])))
        elif phase!='verify':
            state['phase']='verify'
            state['queue']=verification(state,data[0])
        else:
            state['phase']='done'
    state['remaining']=None if limit is None else limit-len(state['jobs'])-len(state['history'])
    state['status']=('paused' if state['paused'] else 'waiting' if state['jobs'] else
                     'stopped' if state['phase']=='done' and not state.get('deferred') else 'limited')
    state['seal']=fingerprint(state)
    return state


def path_coverage(state, report):
    paths=audit.mapped_paths(state['plan'])
    checked=defaultdict(set)
    decided=defaultdict(set)
    pending=Counter()
    for row in report['checks']:
        if row['scope']!='operation':
            continue
        for path in row['paths']:
            if audit.attempted_check(row):
                checked[path].add(row['id'])
            if row['status'] in ('PASS','FAIL'):
                decided[path].add(row['id'])
    for gap in report['gaps']:
        pending.update(gap['paths'])
    return [dict(key=k,label=p.get('label',p['path']),component=p['component'],
                 operation=p['operation'],risk=p['risk'],checked=len(checked[k]),
                 decided=len(decided[k]),gaps=pending[k],critical=k in state['critical'])
            for k,p in paths.items()]


def cause_anchor(report, row, claim):
    anchor = [report[k] for k in ('projectId', 'revision', 'digest')]
    anchor.extend(row[k] for k in ('key', 'scope', 'target', 'paths', 'id', 'source'))
    anchor.extend(claim[k] for k in ('cause', 'consequence'))
    return anchor


def legacy_cause_ref(report, row, claim):
    """Only for reading old indexes. Local path numbers cannot authorize a task link."""
    return row['key'] + '@' + fingerprint(cause_anchor(report, row, claim))[:20]


def cause_ref(report, row, claim):
    """Bind the original observation, independent of a later review or amendment."""
    anchor = cause_anchor(report, row, claim)
    # A late obligation suspends the claim. It is not the author's original
    # obligation. A bounded amendment keeps the original contract on record.
    amendment = row.get('amendment', {})
    require(isinstance(amendment, dict), 'Invalid amendment history')
    anchor.extend([CAUSE_REF_VERSION, amendment.get('originalBasis', row.get('basis'))])
    anchor.extend(row.get(k) for k in ('profile', 'profileSource', 'aspect', 'flow',
                                      'obligation', 'guarantee'))
    return row['key'] + '@' + fingerprint(anchor)[:20]


def cause_index(report, rows):
    """Keep the author’s observations separate from the projected checks.

    A pending draft is useful to a solo reviewer. Never republish a disputed
    fix as a proposal, even if the independent objection is being edited.
    """
    checks = {r['key']: r for r in report['checks']}
    index = {}
    for observation in rows:
        claim = observation.get('reportedAction', observation)
        if claim['category'] not in audit.ACTION:
            continue
        key = observation['key']
        row = checks[key]
        entry = dict(ref=cause_ref(report, row, claim), cause=claim['cause'],
                     consequence=claim['consequence'])
        if 'reportedAction' not in observation and row.get('decision') == 'pending' and not row.get('heldBy'):
            entry['draft'] = {k: claim[k] for k in ('priority', 'fix', 'acceptance')}
        index[key] = entry
    return index


def next_review(state, report):
    """Read actual job membership, not prose, path overlap or future job numbers."""
    issued, queued, lost = {}, set(), {}
    blind_jobs = defaultdict(list)
    for job in state['jobs']:
        for claim in job.get('claims', []):
            issued[claim['key']] = job['number']
        if job['intent'] in ('trace','independent'):
            for path in job['paths']:
                blind_jobs[path['key']].append(job['number'])
    for job in state['queue'] + state.get('deferred', []):
        queued.update(c['key'] for c in job.get('claims', []))
    for item in unresolved(state):
        for claim in item['job'].get('claims', []):
            lost[claim['key']] = item['job']['number']
    missing = set(report['missingVerdicts'])
    priorities = report.get('reviewedPriorities', {})
    choices = []
    for row in report['checks']:
        key = row['key']
        draft = report['causeIndex'].get(key, {}).get('draft', {})
        priority = priorities.get(key, draft.get('priority'))
        if priority not in audit.HIGH:
            continue
        check = row.get('heldBy', key)
        if check in issued:
            status = 'issued'
        elif check in queued:
            status = 'queued'
        elif check in lost:
            status = 'unavailable'
        elif check in missing:
            status = 'notIssued'
        else:
            status = 'evidence'
        choices.append(dict(key=key, check=check, priority=priority, proposed=key not in priorities,
                            status=status, assignment=issued.get(check),
                            unavailable=lost.get(check) if status=='unavailable' else None))
    # A critical path needs two qualifying analyses, not two verdicts on a claim.
    counts = blind_counts(state) if report['criticalRemaining'] else {}
    paths = [dict(path=k, completed=counts[k], assignments=blind_jobs[k])
             for k in report['criticalRemaining']]
    return dict(status=state['status'], outstanding=[j['number'] for j in state['jobs']],
                priorityChecks=sorted(choices, key=lambda c:(c['status']!='issued', c['priority'])),
                criticalPaths=paths)


def export(state,data,rules):
    report=evaluated(state,data,rules)
    report['unavailable']=[i['reply']['unavailable'] for i in unresolved(state)]
    rows,_,_,decisions=data
    missing=[r['key'] for r in rows if (audit.needs_check(r) or r['key'] in state['samples'])
             and r['key'] not in decisions]
    skipped=sum(r['status']=='SKIPPED' for r in report['rules'])
    overview=sum(not a['overview'] for a in report['areas'])
    critical=missing_reviews(state)
    reasons=[]
    for key,n in [('skippedRules',skipped),('missingAreas',overview),
                  ('untouched',len(report['untouched'])),('critical',len(critical)),
                  ('unattempted',len(report['unattempted'])),('verification',len(missing)),
                  ('unavailable',len(report['unavailable']))]:
        if n:
            reasons.append(dict(reason=key,count=n))
    if state['status'] in ('limited','waiting') or state['mode']=='quick':
        reasons.append(dict(reason=state['status'] if state['mode']!='quick' else 'self-check'))
    if state.get('discoverPromises') or state.get('reviewActions'):
        checked=[decisions.get(r['key'],{}) for r in rows if r.get('challenge')]
        report['taskQuality']=dict(total=len(checked),
            decisions=dict(Counter(v.get('decision','pending') for v in checked)),
            failed=dict(Counter(k for v in checked for k,ok in v.get('quality',{}).items() if not ok)))
    if 'flows' in state:
        details=operations.coverage(state,report)
        report['scenarioCoverage']=details
        if 'depthPlan' in state:
            report['flowSources']=details.pop('flowSources')
        skipped_cases=details['counts'].get('SKIPPED',0)
        if details['untraced']:
            reasons.append(dict(reason='untracedFlowPaths',count=len(details['untraced'])))
        if skipped_cases:
            reasons.append(dict(reason='skippedScenarios',count=skipped_cases))
    if state.get('discoverPromises'):
        extra=recheck.coverage(state,*data[:2])
        report['clarificationCoverage']=extra
        unanswered=sum(q['status']=='unanswered' for q in extra['questions'])
        if unanswered:
            reasons.append(dict(reason='unansweredClarifications',count=unanswered))
        inv=invariants.review(state)
        report['invariantCoverage']=inv
        if inv['open']:
            reasons.append(dict(reason='missingInvariants',count=len(inv['open'])))
    report['usage']=depth.measured(state)
    if 'depthPlan' in state:
        progress=depth.coverage(state)
        report['depthCoverage']=progress
        for label,values in [('incompleteTraces',progress['open']),('openProbes',progress['openProbes']),
                             ('unmappedProbes',progress['unmapped'])]:
            if values:
                reasons.append(dict(reason=label,count=len(values)))
    uncertain=(bool(report.get('profileConflicts') or report.get('windowConflicts') or report.get('clarificationCoverage',{}).get('open'))
               or any(r['status'] in ('UNKNOWN','PARTIAL') for r in report['checks']))
    if 'flows' in state:
        unassigned=set(details['unassigned'])-set(report.get('invariantCoverage',{}).get('simple',[]))
        uncertain=uncertain or bool(details['open'] or unassigned)
    if report.get('expected',{}).get('open'):
        reasons.append(dict(reason='unstartedObjects',count=report['expected']['open']))
    if 'mandates' in state:
        sheet = report['mandates'] = expected.mandate_coverage(state)
        if not sheet['reviewed']:
            reasons.append(dict(reason='mandateReview'))
        if sheet['open']:
            reasons.append(dict(reason='openMandates', count=sheet['open']))
        uncertain = uncertain or sheet['uncertain']
    completion=('PAUSED' if state['paused'] else 'INCOMPLETE' if reasons else
                'COMPLETE_WITH_GAPS' if uncertain or report['gaps'] or not report['paths']
                else 'COMPLETE')
    # A mapped candidate still requires human confirmation that it is a real input.
    inventory=state['plan']['inventory'].get('stats',{})
    unconfirmed=unconfirmed_paths(audit.mapped_paths(state['plan']))
    sources=(state['sources'] or {}).get('stats',{})
    history=(state['sources'] or {}).get('history')
    stats=None
    if history:
        stats=dict(base=state['sources']['base'],commits=len(history['commits']),
                   changes=len(history['changes']),**{k:history[k] for k in
                   ('shallow','truncated','filtered','omitted')})
    limited=any(item.get(key) for key in ('overLimit','truncated','nonRegular','binary','redacted')
                for item in (inventory,sources)) or any((stats or {}).get(k) for k in
                ('shallow','truncated','filtered','omitted'))
    if 'inventoryCheck' in state:
        inputs=state['inventoryCheck']
        materials=survey.coverage(state)
        report.update(inventoryCheck=inputs,contractCoverage=materials)
        limited=limited or bool(inputs.get('mapSources',{}).get('open'))
        limited=limited or bool(inputs['missing'] or inputs['unresolved'] or materials['open']
                                or any(inputs['stats'].get(k) for k in ('overLimit','binary','nonRegular','redacted')))
    limited=limited or any(inventory.get(key) for key in (
        'registrationLimit','registrationSyntax','registrationRepeated','registrationConflict'))
    limited=limited or state.get('depthPlan',{}).get('limited',False)
    limited=limited or bool(report.get('flowSources',{}).get('open'))
    if completion=='COMPLETE' and (limited or unconfirmed):
        completion='COMPLETE_WITH_GAPS'
    path_stats=path_coverage(state,report)
    report.update(historyStats=stats,pathCoverage=path_stats,
                  singleCheck=[p['key'] for p in path_stats if p['checked']==1],
                  noDecision=[p['key'] for p in path_stats if not p['decided']],
                  unconfirmed=unconfirmed,inventoryStats=inventory,limitedEvidence=limited,
                  format='praxislint-report-1',mode=state['mode'],completion=completion,
                  blockers=reasons,phase=state['phase'],critical=state['critical'],
                  criticalRemaining=critical,samples=state['samples'],missingVerdicts=missing,
                  reused=state['reused'],queued=len(state['queue'])+len(state.get('deferred',[])),
                  projectId=(state['project'] or {}).get('id'),
                  sourceStats=(state['sources'] or {}).get('stats'),
                  excluded=state['plan'].get('excluded',[]))
    report['coverageSummary'] = review_status.coverage(report)
    report['causeRefVersion'] = CAUSE_REF_VERSION
    report['causeIndex'] = cause_index(report, rows)
    report['causeDigest'] = fingerprint(report['causeIndex'])
    # Preserve only independently supported priority as context for a held effect.
    # The projected question never receives a priority, remedy or authorization.
    observed = {row['key']:row for row in rows}
    priorities = {r['key']:observed[r['key']]['priority'] for r in report['checks']
                  if r.get('heldBy') and r.get('decision')=='confirmed'
                  and r.get('quality',{}).get('priority') is True and r['key'] in report['causeIndex']
                  and 'priority' in observed[r['key']]}
    if priorities:
        report['reviewedPriorities'] = priorities
    if state['mode'] in ('deep','full','exhaustive'):
        report['continuation']=continuation(state,data,rules,report)[0]
        report['nextReview']=next_review(state, report)
    return report


def check_context(payload, expected_revision, expected_map, options):
    """Compare external expectations without replacing the saved inputs."""
    saved=isinstance(payload,dict) and payload.get('format')==FORMAT
    plan=payload.get('plan') if saved else payload
    audit_map=plan.get('audit') if isinstance(plan,dict) else None
    if expected_map is not None:
        require(saved and isinstance(expected_map,dict) and fingerprint(expected_map)==fingerprint(plan),
                'Map or policy changed. Check --expect-map against the saved audit')
    if expected_revision is not None:
        require(isinstance(expected_revision,str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',expected_revision)
                and isinstance(audit_map,dict) and audit_map.get('revision')==expected_revision,
                'Revision changed or incomplete. Supply the full snapshot ID or start a new audit')
    if saved and ('project' in options or expected_revision is not None or expected_map is not None):
        project=options.pop('project',None)
        require(fingerprint(project)==fingerprint(payload.get('project')),
                'Project context differs or is missing. Check --project or start a new audit')


def checked_session(payload):
    require(isinstance(payload,dict) and payload.get('format')==FORMAT,'Invalid program session')
    state=deepcopy(payload)
    seal=state.pop('seal',None)
    require(seal==fingerprint(state),'Invalid program session')
    require(state.get('digest')==pl.digest(),'Changed catalog')
    return state


def assignment(payload,number,expected_map,revision,project):
    """Read one outstanding assignment. Never advance or reconstruct a wave."""
    require(type(number) is int and number>0,'Expected a positive assignment number')
    require(isinstance(expected_map,dict) and revision is not None,
            'Use --assignment with --expect-map and --revision')
    state=checked_session(payload)
    check_context(state,revision,expected_map,{'project':project})
    jobs=state.get('jobs')
    require(state.get('paused') is False and state.get('status')=='waiting' and isinstance(jobs,list)
            and all(isinstance(j,dict) and type(j.get('number')) is int for j in jobs),
            'Expected a waiting program session')
    selected=[j for j in jobs if j['number']==number]
    require(len(selected)==1,'Expected one outstanding job with this number')
    job=selected[0]
    token=job.pop('token',None)
    require(job.get('revision')==revision and job.get('round')==state.get('round')
            and token==fingerprint([state.get('session'),job])[:24],'Invalid assignment')
    job['token']=token
    audit.validate_assignment(job)
    return job


def remember_legacy_paths(state,report):
    # Only migrate on a write. Resolve old aliases from the original export
    # before accepting any additional evidence or changing the assignments.
    if state.get('guarantees') and 'boundPartitions' not in state:
        linked={key for g in state['guarantees'] for key in g['checks']}
        paths={r['key']:r['paths'] for r in report['checks'] if r['key'] in linked and r['paths']}
        state['legacyPartitions']=sorted(paths)
        state['boundPartitions']=paths


def program(payload,replies=(),*,pause=False,resume=False,extend=None,report=False,expected_revision=None,mandates=None,
            expected_map=None,estimate=False,retry=False,auto_continue=None,flows=None,conflicts=False,bind=None,
            revisit=False,questions=False,obligation_keys=None,**options):
    check_context(payload,expected_revision,expected_map,options)
    if obligation_keys is not None:
        require(expected_revision and expected_map and mandates is None and auto_continue is None,
                'Revisit obligations with --revision and --expect-map on a saved checkpoint')
    if auto_continue is not None:
        require(type(auto_continue) is int and auto_continue>0, 'Expected a positive automatic pass limit')
        require(not (report or conflicts or bind is not None or revisit or questions or retry),
                'Enable automatic continuation at startup or on a stopped manual checkpoint')
        if isinstance(payload,dict) and 'format' in payload:
            require(payload.get('status')=='stopped' and 'autoContinue' not in payload
                    and not (mandates is not None or replies or flows is not None or pause or resume),
                    'Enable automatic continuation once on a stopped manual checkpoint')
    if mandates is not None and isinstance(payload,dict) and 'format' in payload:
        require(not (pause or resume or replies or report or estimate or options or retry or conflicts
                     or bind is not None or revisit or questions or flows is not None or extend is not None),
                'Reconcile mandates alone on the latest checkpoint')
        state=checked_session(payload)
        expected.set_mandates(state, mandates, payload['seal'])
        state['seal']=fingerprint(state)
        return state
    if revisit or questions or obligation_keys is not None:
        require(sum((revisit, questions, obligation_keys is not None)) == 1,'Select one recovery phase')
        require(isinstance(payload,dict) and payload.get('format')==FORMAT
                and not (pause or resume or replies or retry or report or estimate or options
                         or conflicts or bind is not None or flows is not None),
                'Use recovery on a saved session alone or with extend')
    if conflicts or bind is not None:
        require(not (conflicts and bind is not None) and not (pause or resume or replies or retry
                or flows is not None or report or estimate or options or extend is not None),
                'Use reconciliation alone')
        original=program(payload,report=True)
        if conflicts and payload['status']=='limited':
            return dict(provisional=True,revision=original['revision'],
                        checks=guarantees.comparison_checks(original))
        sheet=guarantees.worksheet(payload,original)
        if original.get('profileConflicts'):
            sheet['profileConflicts'] = original['profileConflicts']
        if original.get('windowConflicts'):
            sheet['windowConflicts']=original['windowConflicts']
        # A worksheet generated by an older engine can have the same
        # session seal but use a different key for the very same path.
        if any('originalCheck' in row for row in original['checks']):
            sheet['snapshot']=fingerprint(sheet)
        if conflicts:
            return sheet
        groups=guarantees.bind(sheet,bind)
        groups=guarantees.extend(payload.get('guarantees',[]),groups)
        scopes={r['key']:r['scope'] for r in original['checks']}
        require(all(len({scopes[k] for k in g['checks']})==1 for g in groups),
                'Cannot extend a guarantee across scopes')
        updated=deepcopy(payload)
        updated.pop('seal')
        remember_legacy_paths(updated,original)
        updated['guarantees']=deepcopy(groups)
        linked={key for g in groups for key in g['checks']}
        for row in original['checks']:
            key=row['key']
            if row['paths'] and key in linked:
                updated.setdefault('boundPartitions',{}).setdefault(key,list(row['paths']))
        updated['seal']=fingerprint(updated)
        return updated
    require(isinstance(payload,dict),'Expected a map or program session')
    require(not (pause and resume),'Use either pause or resume')
    if 'format' not in payload:
        require(not (replies or report or resume or retry or extend is not None),'Start a session first')
        boundaries = {} if estimate and options.get('repo') is not None else None
        state=start(payload,mandates=mandates,boundaries=boundaries,**options)
        if flows is not None:
            attach_flows(state,flows,False)
        if estimate:
            result=preview(state, boundaries)
            if auto_continue is not None:
                require(state['mode']=='exhaustive','Auto continuation requires Exhaustive')
                result['autoContinue']=auto_continue
            return result
    else:
        require(not options and not estimate,'Session inputs are immutable')
        state=checked_session(payload)
        if not report and state.get('guarantees') and 'boundPartitions' not in state:
            remember_legacy_paths(state,program(payload,report=True))
        if flows is not None:
            require(not (replies or report or retry or resume),'Attach to a completed checkpoint alone')
            attach_flows(state,flows,True)
    if auto_continue is not None:
        require(state['mode']=='exhaustive','Auto continuation requires Exhaustive')
        state['autoContinue']=dict(limit=auto_continue,seen=[])
    if report:
        require(not (pause or resume or replies or retry or extend is not None),'Export the saved state only')
    if extend is not None:
        cap=state['plan'].get('budget')
        require(state['mode']!='quick' and type(extend) is int and extend>0
                and state['limit'] is not None and (cap is None or state['limit']+extend<=cap),
                'Expected positive increase within the map budget')
        state['limit']+=extend
        if state.get('deferred'):
            require(not state['jobs'],'Finish outstanding verification before extending')
            state['queue']=state.pop('deferred')
            state['phase']=state.pop('deferredPhase')
    if resume:
        require(state['paused'],'Session is not paused')
    state['paused']=pause or (state['paused'] and not resume)
    for reply in replies:
        audit.accept(state,reply)
    if retry:
        retry_unavailable(state)
    rules,data=review_inputs(state)
    if obligation_keys is not None:
        revisit_obligations(state,data[0],obligation_keys)
    if revisit:
        revisit_depth(state,data)
    if questions:
        revisit_scenarios(state,data,rules)
    if report:
        return export(state,data,rules)
    advance(state,data,rules)
    # A recovery pass uses normal dispatch, including verification and reservations.
    # A single invocation can only schedule the next wave. No synthetic replies.
    if 'autoContinue' in state and state['status']=='stopped':
        info, queue, signature = continuation(state,data,rules)
        if info['stopReason']=='eligible':
            state.pop('seal')
            state['autoContinue']['seen'].append(signature)
            state['phase']='recovery'
            state['queue']=queue
            advance(state,data,rules)
    return state


def review_inputs(state, *, suspended=None):
    facts,_,catalog,_=pl.load()
    rules={r['id']:r for r in catalog}
    data=audit.review_data(state,rules,facts,suspended=suspended)
    if state.get('discoverPromises') or state.get('reviewActions'):
        for row in data[0]:
            if row['category'] in audit.ACTION:
                row['challenge']=True
    return rules,data


class Once(Action):
    """Reject ambiguous assignment and snapshot selectors before reading files."""
    def __call__(self,parser,namespace,values,option_string=None):
        if getattr(namespace,self.dest) is not None:
            raise ArgumentError(self,'specify only once')
        setattr(namespace,self.dest,values)


def configure(actions):
    import revise
    revise.configure(actions)
    parser=actions.add_parser('program')
    wave_options(parser)
    parser.add_argument('--assignment',type=int,action=Once,metavar='NUMBER',
                        help='Print one outstanding job. Requires --revision, --expect-map and any attached --project')
    parser.add_argument('--mode',choices=LIMITS)
    parser.add_argument('--solo',action=Once,type=Path,help='Compact current-wave search replies from one reviewer')
    parser.add_argument('--mandates',action=Once,type=Path,
                        help='Register required checks at startup or reconcile them on a saved session')
    parser.add_argument('--expect-map',action=Once,type=Path,help='Compare the current map and its policy with a saved session')
    parser.add_argument('--revision',action=Once,help='Check the intended snapshot and any attached --project before continuing')
    parser.add_argument('--repo')
    parser.add_argument('--batch-size',type=int,dest='size')
    parser.add_argument('--critical',action='append')
    parser.add_argument('--support',action='append')
    parser.add_argument('--project',action=Once,type=Path)
    for name in ('evidence','reuse','flows'):
        parser.add_argument('--'+name,type=Path)
    for name in ('pause','resume','preview'):
        parser.add_argument('--'+name,action='store_true')
    parser.add_argument('--extend',type=int)
    parser.add_argument('--bind',type=Path)
    parser.add_argument('--conflicts',action='store_true',
                        help='Compare checks read-only. Limited sessions give a provisional list without a binding snapshot.')
    parser.add_argument('--expand-map',action='store_true')
    parser.add_argument('--auto-continue',action=Once,type=int,metavar='N',
                        help='Exhaustive only: up to N additional recovery passes within the existing limit')
    parser.add_argument('--revisit-obligation',action='append',metavar='KEY',
                        help='Request a focused recheck of a suspended finding. Review coverage separately with revise')
    parser.add_argument('--revisit-depth',action='store_true')
    parser.add_argument('--revisit-scenarios',action='store_true')
    parser.add_argument('--retry-unavailable',action='store_true')
    parser=actions.add_parser('locate',help='List candidate occurrences at a local Git commit')
    parser.add_argument('--repo',required=True)
    parser.add_argument('--revision',required=True)
    parser=actions.add_parser('evidence')
    parser.add_argument('--repo',required=True)
    parser.add_argument('--revision',required=True)
    parser.add_argument('--base')
    parser=actions.add_parser('chains')
    parser.add_argument('--flows',type=Path,required=True)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--reads',type=int)
    parser.add_argument('--bytes',type=int)
    parser.add_argument('--reserve',type=int)
    parser.add_argument('--receipts',type=Path)
    parser=actions.add_parser('flows')
    source=parser.add_mutually_exclusive_group()
    source.add_argument('--operations',type=Path)
    source.add_argument('--invariants',type=Path)
    source.add_argument('--repo')
    parser.add_argument('--html',action='store_true')
    parser=actions.add_parser('requests')
    parser.add_argument('--answers',type=Path)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--html',action='store_true')
    group.add_argument('--markdown',action='store_true')
    group.add_argument('--brief',action='store_true')
    parser=actions.add_parser('backlog', description=(
        'Read the current report from program --export or audit --export on stdin, including for --brief.'))
    parser.add_argument('--project',action=Once,type=Path,required=True)
    parser.add_argument('--previous',action=Once,type=Path,
                        help='Previous backlog JSON (praxislint-backlog-1) for this project')
    parser.add_argument('--matches',action=Once,type=Path)
    plans=parser.add_mutually_exclusive_group()
    plans.add_argument('--match-plan',action='store_true')
    plans.add_argument('--plan-roadmap',action='store_true',help='Assign an advisory order without changing decisions')
    plans.add_argument('--roadmap',type=Path,action=Once,help='Check and show advice for the exact backlog')
    output=parser.add_mutually_exclusive_group()
    for name in ('markdown','html','brief'):
        output.add_argument('--'+name,action='store_true')


def command(args):
    def read(path):
        return pl.strict_json(path.read_text(encoding='utf8'))
    if args.action=='evidence':
        return evidence.collect(args.repo,args.revision,args.base)
    payload=pl.strict_json(sys.stdin.read())
    if args.action=='locate':
        import locate
        return locate.locate(args.repo,args.revision,payload)
    if args.action=='revise':
        import revise
        return revise.command(args,payload,read)
    if args.action=='chains':
        import chains
        document=read(args.flows)
        routing=chains.plan(payload,document,args.workers)
        if all(v is None for v in (args.reads,args.bytes,args.reserve,args.receipts)):
            return routing
        return chains.budgeted(routing,document,args.reads,args.bytes,
                               20 if args.reserve is None else args.reserve,
                               read(args.receipts) if args.receipts else [])
    if args.action=='flows':
        if args.invariants:
            doc=read(args.invariants)
            flow_header=operations.compile_map(payload,[])
            require(isinstance(doc,dict) and set(doc)=={'revision','mapDigest','items'}
                    and all(doc[k]==flow_header[k] for k in ('revision','mapDigest')),
                    'Expected invariant items bound to this revision and flow map')
            result=operations.from_cards(payload,doc['items'])
        else:
            result=operations.compile_map(payload,read(args.operations) if args.operations else [])
        if args.repo is not None:
            import activity
            result['activity']=activity.collect(args.repo,result['revision'],audit.mapped_paths(payload))
        return operations.html(result) if args.html else result
    if args.action=='requests':
        import evidence_requests
        answers=read(args.answers) if args.answers else None
        require(not args.answers or isinstance(answers,dict),'Expected a materials object')
        result=evidence_requests.build(payload,answers)
        if args.brief:
            return evidence_requests.brief(result)
        if args.html:
            return evidence_requests.html(result)
        return evidence_requests.markdown(result) if args.markdown else result
    if args.action=='backlog':
        project=read(args.project)
        require(isinstance(payload,dict) and isinstance(project,dict)
                and payload.get('projectId') in (None,project.get('id')), 'Wrong project')
        previous=read(args.previous) if args.previous else None
        if args.previous:
            require(isinstance(previous,dict),'Expected previous backlog')
        if args.match_plan:
            require(not (args.brief or args.markdown or args.html or args.matches),
                    'Use --match-plan alone for a JSON assignment')
            return backlog.build(payload,project,previous,match_plan=True)
        matches=read(args.matches) if args.matches else None
        if args.matches:
            require(isinstance(matches,dict),'Expected match answers')
        result=backlog.build(payload,project,previous,matches=matches)
        import roadmap
        if args.plan_roadmap:
            require(not (args.brief or args.markdown or args.html),'Use --plan-roadmap for a JSON assignment')
            return roadmap.assignment(result)
        plan=roadmap.apply(result,read(args.roadmap)) if args.roadmap else None
        for flag,render in ((args.brief,backlog.brief),(args.markdown,backlog.markdown),(args.html,backlog.html)):
            if flag:
                return render(result,plan=plan)
        return plan or result
    if args.assignment is not None:
        allowed={'action','assignment','revision','expect_map','project'}
        require(all(
            k in allowed or v is None or v is False or (k=='reply' and not v)
            for k,v in vars(args).items()),'Use --assignment alone with context checks')
        project=read(args.project) if args.project else None
        require(not args.project or isinstance(project,dict),'Expected project object')
        return assignment(payload,args.assignment,read(args.expect_map) if args.expect_map else None,
                          args.revision,project)
    options={k:getattr(args,k) for k in ('mode','limit','width','size','critical','repo','support')
             if getattr(args,k) is not None}
    for name in ('project','evidence','reuse','flows','mandates'):
        path=getattr(args,name)
        if path:
            obj=read(path)
            require(isinstance(obj,dict),'Expected JSON object')
            options['sources' if name=='evidence' else name]=obj
    require(not (args.preview and args.pause),'Preview cannot pause')
    if args.bind:
        options['bind']=read(args.bind)
        require(isinstance(options['bind'],dict),'Expected guarantee groups')
    expected_map=None
    if args.expect_map:
        expected_map=read(args.expect_map)
        require(isinstance(expected_map,dict),'Expected a current operation map')
    if args.expand_map:
        check_context(payload,args.revision,expected_map,options)
        require(not (options or args.auto_continue is not None or args.reply or args.solo or args.conflicts or args.pause or args.resume or
                args.extend is not None or args.revisit_depth or args.revisit_scenarios or args.revisit_obligation or args.retry_unavailable or
                args.export or args.html or args.preview),'Use --expand-map alone')
        program(payload,report=True)
        result=depth.expand_map(payload)
        operations.compile_map(result,[])
        return result
    replies=[read(p) for p in args.reply]
    if args.solo:
        require(not replies and args.revision and expected_map is not None
                and not (args.retry_unavailable or args.expand_map or args.preview),
                'Use --solo on a saved session with --revision and --expect-map')
        checkpoint=checked_session(payload)
        require(checkpoint.get('objectCoverage'), 'Start a new Exhaustive program')
        replies=expected.solo(checkpoint,read(args.solo))
    result=program(payload,replies,expected_revision=args.revision,
                   expected_map=expected_map,obligation_keys=args.revisit_obligation,
                   conflicts=args.conflicts,pause=args.pause,resume=args.resume,
                   extend=args.extend,auto_continue=args.auto_continue,revisit=args.revisit_depth,questions=args.revisit_scenarios,retry=args.retry_unavailable,report=args.export or args.html,estimate=args.preview,**options)
    if args.html:
        from audit_view import render
        return render(result)
    return result
