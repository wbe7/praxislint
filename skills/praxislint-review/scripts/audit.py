"""Coordinate a portfolio of practice reviews and independent operation traces."""
from collections import Counter, defaultdict
from copy import deepcopy
from secrets import token_hex
import re

import praxislint as pl
import depth
from assessment import array, fields, match, obligations, observations, PRECEDENCE, resolve, require, strings, text
from deep_audit import coverage
from discovery import fingerprint
from handoff import (WORK_VERSION, work_groups, effect_disputed, effect_identity as action_identity,
                     same_work, partial_objections, legacy_subject)
from waves import HIGH, index, issue, pack

FORMAT = 'praxislint-audit-1'
ACTION = ('defect','risk','recommendation','opportunity')
DETAILS = 'priority cause consequence fix acceptance'
GROUPS = ('ARC DOC AGT TST UX DEV', 'OPS DEL SUP OBS PERF REL', 'API SEC PRV DAT AI')


def prefix(rule_id):
    return rule_id.split('-')[0]


def mapped_paths(plan):
    paths = index(plan)
    for path in paths.values():
        if plan['audit'].get('facts'):
            path['common'] = plan['audit']['facts']
    return paths


def inherited(path, facts):
    context = path.get('context',{})
    inherited_facts = path.get('common',[])+context.get('facts',[])
    values, conflicts = resolve(inherited_facts,facts)
    return values, conflicts, pl.expand_events(context.get('events',[])),context.get('complete',False)


def schedule(plan, limit):
    """A practice review owns domains. A trace owns distinct entry paths."""
    codes = list(dict.fromkeys(prefix(r['id']) for r in pl.load()[2]))
    require(set(codes)==set(' '.join(GROUPS).split()),'Update practice assignments')
    capacity = limit - int(limit > 1)
    if not capacity:
        return []
    lanes = [s.split() for s in GROUPS]
    if capacity >= 6:
        lanes = [g[:] for g in lanes]
        lanes.append([lanes[0].pop(),lanes[0].pop(),lanes[1].pop(),lanes[2].pop(0)])
    elif capacity <= 2:
        lanes = [codes]
    elif capacity == 3:
        lanes = [lanes[0]+lanes[2][:2], lanes[1]+lanes[2][2:]]
    jobs = [dict(role='practice',areas=areas) for areas in lanes]
    paths = list(mapped_paths(plan).values())
    slots = capacity - len(jobs)
    if slots:
        jobs.extend(dict(role='trace',paths=group) for group in pack(paths,{},slots))
    return jobs


def assess(job, reply, rules, facts, *, scenario_history=None, commitments=None):
    if commitments is None:
        commitments = {}
    # Only use evidence visible in this assignment. A blind review must
    # not inherit another reviewer's conclusions when replaying history.
    def inherit(item,key,scope,paths):
        proof=obligations([item['obligation']],rules)
        require(key in proof,'Mismatched focus obligation')
        for path in paths:
            identity=(text(scope),text(item.get('target')),path)
            prior=commitments.setdefault(identity,{})
            require(prior.get(key,proof[key])==proof[key],'Conflicting focus obligation')
            prior.update(proof)
    for gap in array(job.get('focus',[])):
        if isinstance(gap,dict) and 'obligation' in gap:
            inherit(gap,gap.get('id'),gap.get('scope'),strings(gap.get('paths',[])) or [None])
    for question in array(job.get('recheck',[])):
        if isinstance(question,dict) and 'obligation' in question:
            inherit(question,question.get('rule'),'operation',[text(question.get('path'))])
    optional='notes usage results' if 'scenarios' in job else 'notes usage'
    if 'recheck' in job:
        optional+=' clarifications'
    if 'discover' in job:
        optional+=' invariants'
    if 'depth' in job:
        optional+=' traces'
    if 'probes' in job:
        optional+=' probes'
    fields(reply,'token subjects',optional+' materials' if 'contracts' in job else optional)
    if 'contracts' in job:
        pending={c['file'] for c in job['contracts']}
        for result in array(reply.get('materials',[])):
            fields(result,'file status source')
            name=text(result['file'])
            require(name==result['file'] and name in pending,'Unassigned or duplicate material')
            pending.remove(name)
            require(result['status'] in ('checked','excluded','unknown'),'Invalid material review')
            text(result['source'])
    if job['role']=='practice':
        notes = reply.get('notes')
        require(isinstance(notes,dict) and set(notes)==set(job['areas']),
                'Record a conclusion or specific gap for every assigned area')
        for note in notes.values():
            text(note)
    else:
        require('notes' not in reply,'Unexpected domain notes')
    allowed = {p['key'] for p in job.get('paths',[])}
    rows, profiles = [], []
    seen, assignments = set(), defaultdict(set)
    windows = {}
    assigned = {p['key']:p for p in job.get('paths',[])}
    subjects=array(reply['subjects'])
    # A single reply can have overlapping samples. Resolve its declarations
    # before assessing any check. Reordering subjects cannot hide a promise.
    for subject in subjects:
        fields(subject,'target scope source facts checks','events complete eventSource paths obligations')
        scope,target=text(subject['scope']),text(subject['target'])
        require(scope==subject['scope'] and scope in pl.SCOPES,'Unknown scope')
        eligible = {key for key,rule in rules.items() if scope in rule['scopes']
                    and (job['role']=='trace' or prefix(key) in job['areas'])}
        promises=obligations(subject.get('obligations',[]),eligible)
        for path in strings(subject.get('paths',[])) or [None]:
            known=commitments.setdefault((scope,target,path),{})
            for key,obj in promises.items():
                require(known.get(key,obj)==obj,'Conflicting obligation. Reconcile the source first')
                known[key]=obj
    for subject in subjects:
        scope, target = subject['scope'],text(subject['target'])
        require(scope in pl.SCOPES,'Unknown scope')
        text(subject['source'])
        source = subject['source']
        paths = strings(subject.get('paths',[]))
        require(paths==subject.get('paths',[]),'Non-canonical path IDs')
        require(set(paths)<=allowed and bool(paths)==(job['role']=='trace'),
                'Trace needs assigned paths. Practice uses a named target only')
        who = (scope,target,tuple(sorted(paths)))
        require(who not in seen,'Combine evidence for the same subject')
        seen.add(who)
        profile = subject['facts']
        pl.validate_profile(profile,facts)
        events = pl.expand_events(strings(subject.get('events',[])))
        complete = subject.get('complete',False)
        require(type(complete) is bool,'Expected boolean complete')
        if complete or events or 'eventSource' in subject:
            text(subject.get('eventSource'))
        variants = []
        for path in paths or [None]:
            base,conflicts,prior,closed = inherited(assigned[path] if path else {},facts)
            joined = dict(base)
            for k,v in profile.items():
                if v is not None:
                    require(k not in conflicts and base.get(k) in (None,v),
                            f'{path}: conflicting fact {k}. Reconcile profile first')
                    joined[k]=v
            require((not closed or events<=prior) and (not complete or prior<=events),
                    'Incompatible event windows')
            # A path shared between two samples cannot change its profile
            # or event window merely because one answer groups more paths.
            shared = (scope,target,path)
            if shared in windows:
                known,previous,full = windows[shared]
                require(all(v is None or known.get(k) in (None,v) for k,v in joined.items()),
                        f'{path}: conflicting shared profile')
                require((not full or events|prior<=previous) and
                        (not (complete or closed) or previous<=events|prior),
                        f'{path}: conflicting shared window')
                known.update({k:v for k,v in joined.items() if v is not None})
                windows[shared]=(known,previous|prior|events,full or complete or closed)
            else:
                windows[shared]=(dict(joined),prior|events,complete or closed)
            assigned_promises = {}
            if path and scope=='operation':
                seed = assigned[path].get('context',{})
                assigned_promises = obligations(seed.get('obligations',[]), rules)
            remembered = commitments.setdefault(shared,{})
            for key,obj in assigned_promises.items():
                require(remembered.get(key,obj)==obj,
                        'Conflicting obligation. Reconcile the operation and source first')
                remembered[key]=obj
            levels = {key:match(rule,joined,events|prior,complete or closed,'audit',
                                obligation=remembered.get(key))
                      for key,rule in rules.items() if scope in rule['scopes']}
            for info in levels.values():
                blocked=sorted(set(info['unknown']).intersection(conflicts))
                if blocked:
                    info['mapConflicts']=blocked
            variants.append((joined,events|prior,complete or closed,levels))
            profiles.append(((scope,target,(path,) if path else ()),levels))
        checked = set()
        for row in array(subject['checks']):
            fields(row,'id status source','category nextCheck aspect basis gapAt exclusion '+DETAILS)
            aspect=row.get('aspect')
            if 'aspect' in row:
                require(scope=='operation' and paths and isinstance(aspect,str) and
                        re.fullmatch('[a-z][a-z0-9-]{0,62}',aspect),'Invalid operation aspect')
            key, status = text(row['id']),row['status']
            local=key.startswith('project/')
            require(key==row['id'] and (local or key in levels),f'{key}: incompatible scope {scope}')
            gap = 'gapAt' in row
            if local:
                require(paths and scope=='operation' and re.fullmatch('project/[a-z][a-z0-9-]{0,62}',key),
                        'Expected a scoped project contract')
            if gap:
                # A source for a question is not a promise or a proposed action.
                fields(row,'id status source gapAt nextCheck','aspect category')
                require(local and status=='UNKNOWN','Expected an unanswered project question')
                text(row['source'])
                depth.location(row['gapAt'])
            elif local:
                require(status=='FAIL' and row.get('category') in ('risk','defect'),
                        'Expected a scoped project contract violation')
                fields(row.get('basis'),'promise at')
                text(row['basis']['promise'])
                depth.location(row['basis']['at'])
            else:
                require('basis' not in row,'A catalog rule cannot redefine its basis')
            require(job['role']=='trace' or prefix(key) in job['areas'],f'{key}: outside assignment')
            require((key,aspect) not in checked,f'{key}: duplicate on {target}')
            for path in paths:
                tags=assignments[path,key]
                require(not tags or (aspect and None not in tags and aspect not in tags),
                        f'{key}: repeated path {path}')
                tags.add(aspect)
            if not local and len(variants)>1:
                # Saved sessions group paths by every unresolved branch. Which
                # questions are worth asking is a separate per-path decision.
                grouping = [match(rules[key],values,tags,full,'audit',include_redundant=True,
                                  obligation=variant[key].get('obligation'))
                            for values,tags,full,variant in variants]
                require(all(g==grouping[0] for g in grouping),
                        f'{key}: split paths with different applicability')
            checked.add((key,aspect))
            require(status in ('PASS','FAIL','PARTIAL','UNKNOWN','N/A'),'Unexpected status')
            level = 'project' if local else levels[key]['level']
            if 'exclusion' in row:
                require(status=='N/A' and scope=='operation' and len(paths)==1
                        and not aspect and level in pl.LEVELS,
                        'Exclusion requires one selected operation path without an aspect')
            require(status!='N/A' or level=='na' or 'exclusion' in row,
                    f'{key}: exclusion requires facts, a complete window or a path reason')
            category = row.get('category',{'PASS':'observation','N/A':'excluded',
                                           'PARTIAL':'question','UNKNOWN':'question'}.get(status))
            allowed_kinds = {'PASS':('strength','observation','opportunity'),
                             'FAIL':('defect','risk','recommendation'),
                             'PARTIAL':('question',),'UNKNOWN':('question',),'N/A':('excluded',)}
            require(category in allowed_kinds[status],f'{key}: incompatible category')
            if status in ('UNKNOWN','PARTIAL'):
                text(row.get('nextCheck'))
            if category in ACTION:
                for field in DETAILS.split():
                    text(row.get(field))
                if category=='opportunity':
                    require(row['priority']=='P3','Optional ideas use P3')
                if category=='recommendation':
                    require(row['priority'] in ('P2','P3'),'Recommendations use P2 or P3')
            else:
                require(not set(DETAILS.split()).intersection(row),'Unexpected action')
            check = dict(row,path=target)
            check.pop('category',None)
            check.pop('aspect',None)
            if local and not gap:
                require('nextCheck' not in row,'A violation must have evidence')
                text(row['source'])
                require(row['priority'] in ('P0','P1','P2','P3'),'Invalid project priority')
            elif not local:
                observations({'observations':[check]},levels,[target],'audit')
            relevant = set() if local else set(re.findall('[a-z0-9]+',' '.join(rules[key][l] for l in pl.LEVELS)))
            context = dict(facts={k:v for k,v in profile.items() if k in relevant},
                           events=sorted(events),complete=complete,
                           eventSource=subject.get('eventSource',''),entries=[])
            for k in paths:
                ref = assigned[k]
                seed = ref.get('context',{})
                context['entries'].append(dict(key=k,path=ref['path'],label=ref.get('label',''),
                    source=ref.get('source',''),operation=ref['operation'],component=ref['component'],
                    facts=[f for f in ref.get('common',[])+seed.get('facts',[]) if f['key'] in relevant],
                    events=seed.get('events',[]),eventSource=seed.get('eventSource',''),
                    complete=seed.get('complete',False)))
            rows.append(dict(row,profile=context,category=category,scope=scope,target=target,paths=paths,
                             level=level,ceiling=level if local else levels[key]['ceiling'],profileSource=source,
                             key=f"F{job['number']}.{len(rows)+1}",decision=''))
            if gap:
                rows[-1]['source']=row['gapAt']+' · '+row['source']
            elif local:
                rows[-1]['challenge']=True
            else:
                if 'obligation' in levels[key]:
                    rows[-1].update(obligation=levels[key]['obligation'],
                                    catalogDecision=levels[key]['catalogDecision'])
                    if status=='FAIL':
                        rows[-1]['challenge']=True
                # Keep internal profiles tied to the exact observation, including
                # its aspect. Neither a map seed nor a sibling is this check.
                for _,_,_,variant in variants:
                    variant[key].setdefault('checks',[]).append(rows[-1]['key'])
    if 'scenarios' in job:
        from flows import validate_results
        validate_results(job,reply,rows,scenario_history)
        for row in rows:
            row['flow']=job['flow']['id']
    return rows, profiles


def profile_conflicts(state, rules):
    """Compare explicit facts across assignments, including checkless observations."""
    grouped = defaultdict(lambda: defaultdict(list))
    for item in state['history']:
        for subject in item['reply'].get('subjects', []):
            target = text(subject['target'])
            for path in subject.get('paths', []) or [None]:
                obj = subject_key(subject['scope'], target, path)
                for fact, value in subject['facts'].items():
                    if value is not None:
                        grouped[obj][fact].append(dict(job=item['job']['number'], target=target,
                                                      source=subject['source'], path=path,
                                                      fact=fact, value=value))
    records, affected = [], {}
    paths = mapped_paths(state['plan'])
    terms = {key: set(re.findall('[a-z0-9]+', ' '.join(rule[l] for l in pl.LEVELS)))
             for key, rule in rules.items()}
    for obj, facts in sorted(grouped.items()):
        disputed = sorted(k for k, sources in facts.items() if len({s['value'] for s in sources}) > 1)
        if not disputed:
            continue
        sources = sorted((s for k in disputed for s in facts[k]),
                         key=lambda s: (s['fact'], s['job'], s['source'], s['target'], s['value']))
        path = sources[0]['path']
        keys = [k for k in rules if obj[0] in rules[k]['scopes'] and terms[k].intersection(disputed)]
        record = dict(scope=obj[0], target=sources[0]['target'], paths=[path] if path else [],
                      facts=disputed, sources=sources, rules=keys,
                      nextCheck='Сверить признаки ' + ', '.join(disputed) +
                                ' по обоим основаниям. Разделить разные операции и повторить проверку.')
        if path:
            record.update(component=paths[path]['component'], target=paths[path]['operation'])
        records.append(record)
        for key in keys:
            affected[obj, key] = record
    return records, affected


def window_conflicts(state, rules):
    """A session fixes the revision, map and period. Citations identify sources.
    Compare whole subjects even when their check lists are empty.
    """
    grouped = defaultdict(list)
    for item in state['history']:
        for subject in item['reply'].get('subjects', []):
            complete = subject.get('complete', False)
            if not complete and not subject.get('events'):
                continue
            events = sorted(pl.expand_events(strings(subject.get('events', []))))
            target = text(subject['target'])
            source = dict(job=item['job']['number'], target=target, source=subject['source'],
                          eventSource=subject['eventSource'], events=events, complete=complete)
            for path in subject.get('paths', []) or [None]:
                grouped[subject_key(subject['scope'], target, path)].append(dict(source, path=path))

    conflicts, affected = [], {}
    paths = mapped_paths(state['plan'])
    for obj, sources in sorted(grouped.items()):
        full = [set(s['events']) for s in sources if s['complete']]
        if not full:
            continue
        # A partial observation asserts presence only. Every reported event
        # must be present in every exhaustive declaration on this object.
        disputed = {e for s in sources for e in s['events']} - set.intersection(*full)
        if not disputed:
            continue
        sources = [s for s in sources if s['complete'] or disputed.intersection(s['events'])]
        sources.sort(key=lambda s: (s['job'], s['target'], s['source'], s['eventSource'],
                                    s['complete'], s['events']))
        scope = obj[0]
        path = sources[0]['path']
        # Keep the same audit gate as assessment.match. Product checks do
        # not depend on a change event, even when their catalog row lists it.
        keys = [key for key, rule in rules.items() if scope in rule['scopes']
                and rule['kind'] != 'product' and disputed.intersection(rule['events'].split(','))]
        record = dict(scope=scope, target=sources[0]['target'], paths=[path] if path else [],
                      window=state['plan']['audit']['window'], events=sorted(disputed),
                      sources=sources, rules=keys,
                      nextCheck='Сверить границы окна и события по каждому источнику. '
                                'Повторить проверку с согласованным окном в новой сессии.')
        if path:
            record.update(component=paths[path]['component'], target=paths[path]['operation'])
        conflicts.append(record)
        for key in keys:
            affected[obj, key] = record
    return conflicts, affected


def partition_observations(state, rows, pending, rules):
    # An observation can acquire an exclusion and a local contract in either
    # order. Assign stable path keys once, before either can change a verdict.
    # Retain the original order from the immutable reply, not arrival order.
    exclusions={(r['scope'],p,r['id']) for r in rows if r['status']=='N/A'
                for p in r['paths']}
    linked={k for g in state.get('guarantees',[]) for k in g['checks']}
    separated={k.split('-other',1)[0] for k in linked.union(state.get('samples',[]))
               if '-other' in k}
    locked=set()
    contested_keys=None
    for row in list(rows):
        paths=row['paths']
        if (len(paths)<2 or row['category'] in ACTION or row['status'] not in ('PASS','N/A')):
            continue
        key=row['key']
        saved=state.get('boundPartitions',{}).get(key)
        if key in linked and not saved:
            # Legacy exports used the original key for the *unaffected*
            # paths of a partially disputed promise. Replay that split first.
            continue
        if key in state.get('legacyPartitions',{}):
            if saved!=paths:
                disputed=deepcopy(row)
                disputed['key']+='-scope'
                rows.append(disputed)
                for part,keep in [(row,True),(disputed,False)]:
                    part['paths']=[p for p in paths if (p in saved)==keep]
                    part['profile']['entries']=[e for e in part['profile']['entries']
                                                if e['key'] in part['paths']]
            locked.add(key)
            continue
        if saved==paths:
            locked.add(key)
            continue
        excluded=sum((row['scope'],p,row['id']) in exclusions for p in paths)
        disputed=sum(1 for p in paths
                     if (k:=(subject_key(row['scope'], row['target'], p), row['id'])) in pending
                     and row.get('obligation') != pending[k])
        if contested_keys is None:
            contested_keys = (window_conflicts(state, rules)[1].keys()
                              | profile_conflicts(state, rules)[1].keys())
        contested=sum((subject_key(row['scope'],row['target'],p),row['id']) in contested_keys
                      for p in paths)
        if not (saved or key in separated or 0<excluded<len(paths) or 0<disputed<len(paths)
                or 0<contested<len(paths)):
            continue
        entries={e['key']:e for e in row['profile']['entries']}
        for n,path in enumerate(paths):
            part=deepcopy(row) if n else row
            if n:
                part['key']=key+('-other' if n==1 else f'-other{n}')
                rows.append(part)
            part['originalCheck']=key
            part['paths']=[path]
            part['profile']['entries']=[entries[path]]
    return locked


def review_data(state, rules, facts):
    rows, profiles, notes, decisions = [], [], {}, {}
    scenario_history = set()
    declared = {}
    for item in state['history']:
        job,reply = item['job'], item['reply']
        if 'unavailable' in reply:
            continue
        if job['role']=='verify':
            decisions.update({v['key']:v for v in reply['verdicts']})
        else:
            # No prior answer is visible to an independent reviewer.
            commitments = {}
            findings, contexts = assess(job,reply,rules,facts,scenario_history=scenario_history,
                                        commitments=commitments)
            for (scope,target,path),entries in commitments.items():
                for key,obj in entries.items():
                    identity=subject_key(scope,target,path),key
                    require(declared.setdefault(identity,obj)==obj,
                            'Conflicting obligations for one path. Reconcile and start a fresh session')
            rows.extend(findings)
            profiles.extend(contexts)
            if job.get('intent') not in ('materials','probe'):
                notes.update(reply.get('notes',{}))
    seeds = mapped_paths(state['plan']) if 'plan' in state else {}
    for k,path in seeds.items():
        if not path.get('context') and not path.get('common'):
            continue
        base,_,events,closed = inherited(path,facts)
        promises=obligations(path.get('context',{}).get('obligations',[]),rules)
        levels = {key:match(rule,base,events,closed,'audit',obligation=promises.get(key))
                  for key,rule in rules.items() if 'operation' in rule['scopes']}
        profiles.append((('operation',path['operation'],(k,)),levels))
    # A late promise must not inherit a prior unbound verdict. Path aliases
    # share coverage but cannot borrow proof from another named target.
    pending={}
    if declared:
        for row in rows:
            if row['status'] not in ('PASS','FAIL','N/A'):
                continue
            for path in row['paths'] or [None]:
                identity=subject_key(row['scope'],row['target'],path),row['id']
                if identity in declared and row.get('obligation')!=declared[identity]:
                    pending[identity]=declared[identity]
    locked=partition_observations(state,rows,pending,rules) if 'samples' in state else set()
    if pending:
        for row in list(rows):
            unresolved=[dict(pending[k],path=path) for path in row['paths'] or [None]
                        if (k:=(subject_key(row['scope'],row['target'],path),row['id'])) in pending
                        and row.get('obligation') != pending[k]]
            if unresolved and row['status'] in ('PASS','FAIL','N/A'):
                # Keep uncontested observations on other paths. Never split an
                # action automatically: its cause and remedy can span the group.
                if len(unresolved)<len(row['paths']) and row['category'] not in ACTION and row['key'] not in locked:
                    disputed=deepcopy(row)
                    disputed['key']+='-scope'
                    rows.append(disputed)
                    affected={item['path'] for item in unresolved}
                    for part,keep in [(row,False),(disputed,True)]:
                        part['paths']=[p for p in part['paths'] if (p in affected)==keep]
                        part['profile']['entries']=[e for e in part['profile']['entries']
                                                    if e['key'] in part['paths']]
                    row=disputed
                references=' · '.join(' / '.join([obj['path'] or row['target'],obj['promise'],obj['source']])
                                      for obj in unresolved)
                # Preserve the author's observation without releasing a draft or
                # treating the old remedy as evidence for the new obligation.
                if row['category'] in ACTION:
                    row['reportedAction']={k:row[k] for k in ('category','cause','consequence')}
                    row['withheldWork'] = same_work(row)[2]
                row.update(reportedStatus=row['status'],status='UNKNOWN',category='question',
                           nextCheck='Сверить обязательство на тех же путях и повторить проверку · '+references,
                           pendingObligations=unresolved)
                row.pop('challenge',None)
                for name in DETAILS.split():
                    row.pop(name,None)
    return rows, profiles, notes, decisions


def needs_check(row):
    return row.get('priority') in HIGH or row['category'] in ('recommendation','opportunity') or row.get('challenge',False)


def revision_request(row):
    """Retain the independent objections while withholding the rejected action."""
    quality = row.get('quality', {})
    if row.get('decision') != 'disputed' or quality.get('supported') is not True:
        return
    prompts = dict(
        rule='Установить применимое требование и его источник для этой операции.'
             if row['scope'] == 'operation' else 'Сверить применимость правила к этому объекту.',
        minimal='Обосновать наименьшее достаточное изменение.',
        testable='Задать проверяемый результат и соседний штатный случай.',
        priority='Обосновать срочность масштабом последствий.')
    needs = [name for name in prompts if quality.get(name) is False]
    if needs:
        row['revisionNeeds'] = needs
        row['nextCheck'] = ' '.join([row['nextCheck'], *(prompts[name] for name in needs),
                                    'Повторно проверить задачу независимо.'])


def project(rows, decisions):
    """Keep open effects and suspended remedies separate when projecting checks."""
    def remember(index, identity, row):
        # Keep every question. Choose a stable reference for the single heldBy field.
        if identity not in index or row['key'] < index[identity]['key']:
            index[identity] = row

    pending = {}
    suspended = {}
    for row in rows:
        if 'withheldWork' in row:
            row['withheldWorkVersion'] = WORK_VERSION
            if 'reportedAction' in row:
                row['withheldEffect'] = fingerprint(action_identity(row, row['reportedAction']))
            remember(suspended, row['withheldWork'], row)
            # A prior objection to the effect still holds even if a second
            # proposal suggests a different remedy for the same observation.
            if effect_disputed(row):
                remember(pending, row['withheldEffect'], row)
        # A conflicting check is already a question. Keep its independent
        # review separate from the unresolved disagreement.
        if row['category'] in ACTION and needs_check(row):
            verdict = decisions.get(row['key'],{})
            row['decision'] = verdict.get('decision','pending')
            row['verification'] = verdict.get('source','Требуется независимая сверка')
            if 'rootCause' in verdict:
                row['rootCause']=verdict['rootCause']
            if 'counterexample' in verdict:
                row['counterexample']=verdict['counterexample']
                row['quality']=verdict['quality']
            if row['decision']!='confirmed':
                remember(pending, fingerprint(action_identity(row)), row)
    if not pending and not suspended:
        return
    # A remedy withheld on one effect must not escape under another rule
    # with different grounds or an additional acceptance check.
    actions = [(row, fingerprint(action_identity(row)), same_work(row)[2])
               for row in rows if row['category'] in ACTION]
    families = work_groups((row for row, _, _ in actions), rows)
    held = suspended
    suspended = {}
    for work, blocker in held.items():
        remember(suspended, families.get(work, work), blocker)
    for row, effect, work in actions:
        if effect in pending:
            remember(suspended, families[work], pending[effect])
    objections = [(row, [(*legacy_subject(row), 'effect', effect)]) for effect, row in pending.items()]
    objections.extend((row, [(*legacy_subject(row), 'work', work)]) for work, row in held.items())
    for row, blocker, _ in partial_objections((r for r, _, _ in actions), objections):
        remember(suspended, families[same_work(row)[2]], blocker)
    for row, effect, work in actions:
        blocker = pending.get(effect) or suspended.get(families[work])
        if not blocker:
            continue
        if row.get('decision') in ('disputed','unknown','pending'):
            blocker = row
        # revision_request extends nextCheck in place. Use the original
        # verdict so the order of peers cannot change a sibling's reason.
        reason = blocker.get('verification') or blocker['nextCheck']
        if row['key'] != blocker['key']:
            row['heldBy'] = blocker['key']
            reason = f"Сверить связанную причину {blocker['key']} · {reason}"
        row.update(status='UNKNOWN', category='question', nextCheck=reason,
                   withheldWorkVersion=WORK_VERSION, withheldWork=work, withheldEffect=effect)
        revision_request(row)
        for k in DETAILS.split():
            row.pop(k, None)


def subject_key(scope,target,path):
    return (scope,path) if path else (scope,target,None)


def attempted_check(row):
    # Missing a local contract does not start a path or assess a guarantee.
    return row['status']!='N/A' and 'gapAt' not in row


def summarize(state, rules, data):
    rows, profiles, notes, decisions = data
    project(rows,decisions)
    observed, touched, excluded_paths = set(),set(),set()
    counts, missing = defaultdict(Counter),defaultdict(Counter)
    for r in rows:
        counts[r['id']][r['status']]+=1
        if r['scope']=='operation' and attempted_check(r):
            touched.update(r['paths'])
        if r['status']=='N/A' and 'exclusion' in r:
            excluded_paths.add((subject_key(r['scope'],r['target'],r['paths'][0]),r['id']))
        if r['status'] in ('PASS','FAIL'):
            for path in r['paths'] or [None]:
                observed.add((subject_key(r['scope'],r['target'],path),r['id']))
    gaps = {}
    for who,levels in profiles:
        scope,target,paths = who
        for key,info in levels.items():
            identity = (subject_key(scope,target,paths[0] if paths else None),key)
            level = info['level']
            # A scoped exclusion settles only this pair. It does not start a
            # path, earn a PASS or satisfy an independent contract.
            if identity in excluded_paths and 'obligation' not in info:
                continue
            if level not in ('must','should') or identity in observed:
                continue
            if identity not in gaps or ('obligation' not in gaps[identity] and level=='must'):
                gaps[identity] = dict(scope=scope,target=target,paths=list(paths),id=key,level=level)
                if 'obligation' in info:
                    gaps[identity].update(obligation=info['obligation'],catalogDecision=info['catalogDecision'])
    for gap in gaps.values():
        missing[gap['id']][gap['level']]+=1
    areas, catalog = {}, []
    by_kind = {kind:dict(total=0,reviewed=0,decided=0) for kind in pl.KINDS}
    for key,rule in rules.items():
        code = prefix(key)
        row = dict(id=key,area=rule['area'],kind=rule['kind'],requirement=rule['requirement'],
                   scopes=rule['scopes'],counts=dict(counts[key]),
                   status=min(counts[key],key=PRECEDENCE.index,default='SKIPPED'),
                   missingMust=missing[key]['must'],missingShould=missing[key]['should'])
        catalog.append(row)
        area = areas.setdefault(code,dict(code=code,area=rule['area'],reviewed=0,total=0,fail=0,
                decided=0,overview=code in notes,
                missingMust=0,missingShould=0,reason=notes.get(code,'Обзор направления не получен')))
        for group in (area,by_kind[rule['kind']]):
            group['total']+=1
            group['reviewed']+=bool(counts[key])
            group['decided']+=bool(counts[key]['PASS'] or counts[key]['FAIL'])
        area['fail']+=counts[key]['FAIL']
        for field in ('missingMust','missingShould'):
            area[field]+=row[field]
    paths = index(state['plan'])
    # A sibling declaration may be outside this sample, even if its only
    # checked neighbour is a PASS. Keep just the colliding portable addresses.
    from continuity import map_collisions
    ambiguous = map_collisions(state['plan'], paths)
    return dict(revision=state['plan']['audit']['revision'],digest=state['digest'],
                **({'ambiguousEntries':sorted(ambiguous)} if ambiguous else {}),
                status=state['status'],limit=state['limit'],remaining=state['remaining'],
                waiting=len(state['jobs']),used=len(state['history']),paths=len(paths),
                started=len(touched),untouched=[k for k in paths if k not in touched],
                unavailable=[item['reply']['unavailable'] for item in state['history']
                             if 'unavailable' in item['reply']],
                checks=rows,areas=list(areas.values()),rules=catalog,byKind=by_kind,
                gaps=sorted(gaps.values(),key=lambda g:g['level']))


def start(plan,limit,width):
    require('inventory' in plan and 'audit' in plan,'Expected a fresh operation map')
    limit = plan.get('budget',5) if limit is None else limit
    width = 2 if width is None else width
    require(type(limit) is int and 0<=limit<=8 and type(width) is int and 1<=width<=8,
            'Expected limit 0..8 and width 1..8')
    if 'budget' in plan:
        require(type(plan['budget']) is int and limit<=plan['budget'],'Limit exceeds map budget')
    if plan['audit'].get('operations'):
        require(not coverage(plan)['unassigned'],'Assign or exclude all entries')
        # Maps describe entry paths. Broader promises belong to an explicitly
        # scoped subject and cannot be inherited from a nearby operation.
        allowed={r['id'] for r in pl.load()[2] if 'operation' in r['scopes']}
        for op in plan['audit']['operations']:
            obligations(op.get('obligations',[]),allowed)
    else:
        # An empty automatic inventory still permits a repository review.
        # Reuse the full partition validator, including exclusions. This temporary
        # contract exists only for validation and never creates an assignment.
        require(plan['audit'].get('operations')==[],'Expected operations')
        probe=deepcopy(plan)
        probe['audit']['operations']=[dict(component='review',operation='inventory',
                entries=[],paths=['inventory'],source='inventory',effect='scope',
                risk='unknown',reason='validation')]
        require(not coverage(probe)['unassigned'],'Unassigned entries')
    require(not any(op.get('observations') for op in plan['audit']['operations']),
            'Use a fresh map without prior observations')
    return dict(format=FORMAT,plan=plan,digest=pl.digest(),session=token_hex(16),
                limit=limit,width=width,queue=schedule(plan,limit),round=0,jobs=[],history=[])


def advance(state,rows):
    if not state['jobs']:
        if state['queue']:
            state['round']+=1
            for _ in range(min(state['width'],len(state['queue']))):
                issue(state,**state['queue'].pop(0))
        elif (len(state['history'])<state['limit'] and
              not any(i['job']['role']=='verify' for i in state['history'])):
            claims = [r for r in rows if needs_check(r)]
            if claims:
                state['round']+=1
                issue(state,'verify',claims=claims)
    state['remaining']=state['limit']-len(state['jobs'])-len(state['history'])
    state['status']='waiting' if state['jobs'] else 'stopped'
    state['seal']=fingerprint(state)
    return state


def accept(state,reply):
    require(isinstance(reply,dict),'Expected response object')
    job=next((j for j in state['jobs'] if j['token']==reply.get('token')),None)
    require(job is not None,'Unknown or already consumed token')
    bounds=state.get('depthPlan',{}).get('bounds')
    depth.validate(job,reply,bounds)
    if 'clarifications' in reply:
        import recheck
        recheck.validate(job,reply,bounds)
    if bounds is not None:
        for subject in array(reply.get('subjects',[])):
            require(isinstance(subject,dict),'Expected subject')
            for check in array(subject.get('checks',[])):
                require(isinstance(check,dict),'Expected check')
                if 'gapAt' in check:
                    depth.location(check['gapAt'],bounds)
                if 'basis' in check:
                    fields(check['basis'],'promise at')
                    depth.location(check['basis']['at'],bounds)
    if 'invariants' in reply:
        import invariants
        import flows
        require(job['role']=='trace' and job.get('discover')==list(flows.TRAITS),'Unexpected invariant')
        for card in array(reply['invariants']):
            invariants.validate(card,{p['key'] for p in job['paths']},flows.TRAITS,bounds,job.get('questions'))
    if 'unavailable' in reply:
        fields(reply,'token unavailable','usage')
        text(reply['unavailable'])
    elif job['role']=='verify':
        fields(reply,'token verdicts','usage')
        expected = {c['key'] for c in job['claims']}
        challenge = {c['key'] for c in job['claims'] if c.get('challenge')}
        for v in array(reply['verdicts']):
            fields(v,'key decision source','counterexample quality rootCause')
            require(v['decision'] in ('confirmed','disputed','unknown'),'Invalid decision')
            if 'rootCause' in v:
                fields(v['rootCause'],'boundary mechanism')
                for name in v['rootCause'].values():
                    require(text(name)==name,'Noncanonical cause')
            if text(v['key']) in challenge and v['decision']!='unknown':
                require(isinstance(v.get('counterexample'),str) and v['counterexample'].strip()
                        and isinstance(v.get('quality'),dict),
                        'A challenged verdict requires a non-empty counterexample and quality flags')
                text(v.get('counterexample'))
                quality=v.get('quality')
                fields(quality,'supported minimal testable priority rule')
                require(all(type(b) is bool for b in quality.values()),'Use boolean quality criteria')
                require(all(quality.values())==(v['decision']=='confirmed'),'Inconsistent verification')
            else:
                fields(v,'key decision source')
            require(text(v['key'])==v['key'] and v['key'] in expected,'Invalid verification key')
            expected.remove(v['key'])
            text(v['source'])
        require(not expected,'Missing decisions')
    state['history'].append(dict(job=job,reply=reply))
    state['history'].sort(key=lambda i:i['job']['number'])
    state['jobs'].remove(job)


def audit(payload,replies=(),limit=None,width=None,export=False):
    require(isinstance(payload,dict),'Expected map or audit session')
    facts,_,catalog,_ = pl.load()
    rules = {r['id']:r for r in catalog}
    state=deepcopy(payload)
    if 'format' in state:
        require(limit is None and width is None,'Cannot change session budget')
        seal=state.pop('seal',None)
        require(state['format']==FORMAT and seal==fingerprint(state),'Invalid audit session')
        require(state['digest']==pl.digest(),'Changed catalog')
    else:
        require(not replies and not export,'Start a session first')
        state=start(state,limit,width)
    require(not (export and replies),'Save replies before exporting')
    for reply in replies:
        accept(state,reply)
    if export:
        # Reuse the same conflict projection before handing an audit to
        # backlog. The compatibility protocol has no sampled decisions.
        from program import evaluated
        view = dict(state, samples=[])
        return evaluated(view, review_data(view, rules, facts), rules)
    data=review_data(state,rules,facts)
    return advance(state,data[0])


def validate_assignment(job):
    fields(job,'role number round revision digest token','areas paths claims intent focus profile sources retryOf contexts flow scenarios lens direction contracts shared depth probes discover missingPromises questions guidance recheck resumeCases targets')
    require(job['digest']==pl.digest(),'Changed catalog')
    require(job['role'] in ('trace','practice','verify'),'Unexpected role')
    if job.get('intent')=='scenario' or 'flow' in job or 'scenarios' in job or 'resumeCases' in job:
        require(job.get('intent')=='scenario' and 'flow' in job and 'scenarios' in job
                and job['role']=='trace','Invalid scenario job')
    if job['role']=='practice':
        require(isinstance(job.get('areas'),list),'Expected practice domains')
        strings(job['areas'])
    else:
        field = 'paths' if job['role']=='trace' else 'claims'
        require(all(isinstance(r,dict) and isinstance(r.get('key'),str)
                    for r in array(job.get(field))),'Expected assignment keys')


def validate_reply(job,reply):
    """Offline preflight without disclosing other jobs or the full session."""
    validate_assignment(job)
    state=dict(jobs=[job],history=[])
    accept(state,reply)
    facts,_,catalog,_ = pl.load()
    rows,_,_,_=review_data(state,{r['id']:r for r in catalog},facts)
    return dict(valid=True,checks=len(rows),verdicts=len(reply.get('verdicts',[])))


def command(payload,args):
    if args.validate:
        require(not (args.reply or args.export or args.html or args.width is not None
                     or args.limit is not None),'Use --validate alone')
        return validate_reply(pl.strict_json(args.validate.read_text(encoding='utf8')),payload)
    responses=[pl.strict_json(p.read_text(encoding='utf8')) for p in args.reply]
    result=audit(payload,responses,args.limit,args.width,args.export or args.html)
    if args.html:
        from audit_view import render
        return render(result)
    return result
