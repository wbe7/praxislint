"""Review identity across two frozen observations. No inference from text similarity."""
from collections import Counter, defaultdict
import re

from assessment import array, fields, require, strings, text
from discovery import fingerprint


FORMAT = 'praxislint-match-1'


def location(value):
    """Ignore only the final line of a single source address. Keep prose intact."""
    if isinstance(value, str):
        match = re.fullmatch(r'([\w./+() -]+):[1-9][0-9]{0,7}', value)
        if match:
            return [match[1]]
    return value


def entry_identity(entry):
    # An inventory number is local to one map. A real path still matters
    # even when a display label is present.
    path = entry.get('path')
    if isinstance(path, str) and path == entry.get('key') and entry.get('label') and re.fullmatch(r'E[0-9]+', path):
        path = None
    return fingerprint([entry.get('component'), entry.get('operation'), entry.get('label'),
                        path, location(entry.get('source'))])


def identified(entry):
    if not all(isinstance(entry.get(k), str) and entry[k].strip()
               for k in ('component', 'operation', 'source')):
        return False
    label, path = entry.get('label'), entry.get('path')
    return bool((isinstance(label, str) and label.strip()) or
                (isinstance(path, str) and path.strip() and not re.fullmatch(r'E[0-9]+', path)))


def entry_address(entry):
    """The portable address used by Drift and by the original finding key."""
    require(isinstance(entry, dict) and isinstance(entry.get('source', ''), str),
            'Expected audit path')
    return dict(component=text(entry['component']) if 'component' in entry else None,
                operation=text(entry.get('operation')), label=text(entry.get('label') or entry.get('path')),
                source=re.sub(r'(?::\d+|#/\d+)$', '', entry.get('source', '')))


def entries(row):
    require(isinstance(row, dict), 'Expected audit check')
    profile = row.get('profile', {})
    require(isinstance(profile, dict), 'Expected audit profile')
    values = array(profile.get('entries', []))
    require(all(isinstance(e, dict) for e in values), 'Expected audit inputs')
    return values


def collisions(inputs):
    """Multiple checks of one local input are not a collision."""
    seen, ambiguous = {}, set()
    for entry in inputs:
        if not identified(entry):
            continue
        signature = fingerprint(entry_address(entry))
        key = entry.get('key')
        if not isinstance(key, str) or not key.strip() or seen.setdefault(signature, key) != key:
            ambiguous.add(signature)
    return ambiguous


MAP_RECHECK = ('Сверьте регистрацию, исключение и фактическую операцию по источнику. '
               'Номер строки не различает переносимые адреса. При доказанном различии '
               'подготовьте отдельно проверенную карту и повторите сверку без переноса одобрения. '
               'До разрешения неоднозначности передача приостановлена.')


def map_conflicts(plan, paths):
    """Group once per portable address, even if many registrations overlap."""
    excluded = {key for row in plan.get('excluded', []) for key in row['entries']}
    inactive = defaultdict(list)
    for entry in plan['inventory']['entries']:
        if entry['id'] in excluded:
            file = re.sub(r'(?::\d+|#/\d+)$', '', entry['source'])
            inactive[text(entry['label']), file].append(dict(id=entry['id'], source=entry['source']))
    active = defaultdict(list)
    addresses = {}
    has_label = set()
    for entry in paths.values():
        if not identified(entry):
            continue
        address = entry_address(entry)
        signature = fingerprint(address)
        addresses[signature] = address
        active[signature].append(dict(id=entry['key'], source=entry['source']))
        if entry.get('label'):
            has_label.add(signature)
    groups = []
    for signature, peers in sorted(active.items()):
        address = addresses[signature]
        others = inactive.get((address['label'], address['source']), []) if signature in has_label else []
        reasons = []
        if len(peers) > 1:
            reasons.append('same-component-operation-label-file')
        if others:
            reasons.append('excluded-same-label-file')
        if reasons:
            groups.append(dict(fingerprint=signature, address=address, active=peers, excluded=others,
                               reasons=reasons, nextCheck=MAP_RECHECK))
    return groups


def map_collisions(plan, paths):
    return {g['fingerprint'] for g in map_conflicts(plan, paths)}


def map_warnings(plan, paths):
    groups = map_conflicts(plan, paths)
    return (dict(ambiguousEntries=[g['fingerprint'] for g in groups], entryConflicts=groups)
            if groups else {})


def ambiguities(report):
    # Older exports lack the map hints. Inspect *all* observations before
    # removing passes, exclusions and findings from other rules or targets.
    inputs = (e for row in array(report.get('checks')) for e in entries(row))
    return collisions(inputs).union(strings(report.get('ambiguousEntries', [])))


def input_addresses(rows):
    return {fingerprint(entry_address(e)) for row in rows for e in entries(row) if identified(e)}


def guarantee_binding(peers, counts):
    """A group must identify exactly its members, including those outside a card."""
    refs = strings(peers[0]['guarantee']['checks'])
    keys = [peer.get('key') for peer in peers]
    if set(keys) != set(refs) or any(counts[k] != 1 for k in keys):
        return dict(identityIncomplete=True)
    members = []
    for peer in peers:
        inputs = entries(peer)
        if (peer.get('identityIncomplete') or [e.get('key') for e in inputs] != peer.get('paths')
                or not all(map(identified, inputs))):
            return dict(identityIncomplete=True)
        subject = {k:peer.get(k) for k in ('scope', 'target', 'id', 'aspect', 'flow', 'status',
                                           'category', 'cause', 'consequence')}
        members.append(fingerprint([subject, location(peer.get('source')),
                                    sorted(map(entry_identity, inputs))]))
    if len(members) == 1:
        return {}
    return dict(guaranteeMembers=dict(identity=fingerprint(sorted(members)),
                                      inputs=sorted(input_addresses(peers))))


def bind_checks(rows, ambiguous):
    """Keep original links in evidence and bind each group before filtering."""
    prepared = []
    groups = defaultdict(list)
    counts = Counter()
    for row in rows:
        require('identityIncomplete' not in row and 'guaranteeMembers' not in row,
                'Match metadata belongs to the backlog only')
        if ambiguous and input_addresses([row]) & ambiguous:
            row = dict(row, identityIncomplete=True)
        if 'key' in row:
            counts[text(row['key'])] += 1
        name = None
        if 'guarantee' in row:
            group = row['guarantee']
            fields(group, 'operation stage condition promise source checks')
            name = fingerprint(dict(group, checks=sorted(strings(group['checks']))))
            groups[name].append(row)
        prepared.append((name, row))
    bindings = {name:guarantee_binding(peers, counts) for name, peers in groups.items()}
    for name, row in prepared:
        yield dict(row, **bindings[name]) if name else row


def stable_links(row):
    if 'guarantee' in row:
        group = row['guarantee']
        require(isinstance(group, dict), 'Expected guarantee')
        # The row itself proves a single self-reference, even on an old
        # baseline. Larger groups need the resolved membership in evidence.
        if group.get('checks') == [row.get('key')] or 'guaranteeMembers' in row:
            return dict(row, guarantee=dict(group, checks=[]))
    return row


def owner_scope(project, digest, rows, *, aligned=False, numbered=False):
    """Bind a decision to all members, inputs and grounds, apart from local numbering."""
    claims = []
    seen = {}
    for row in rows:
        require(isinstance(row, dict), 'Expected owner evidence')
        if row.get('identityIncomplete'):
            return None
        if not numbered:
            row = stable_links(row)
        data = {k:v for k,v in row.items() if k not in ('key','paths','priorSubjects')}
        profile = row.get('profile', {})
        require(isinstance(profile, dict), 'Expected owner profile')
        entries = array(profile.get('entries', []))
        require(all(isinstance(e, dict) for e in entries), 'Expected owner inputs')
        if [e.get('key') for e in entries] != row.get('paths', []):
            return None
        inputs = []
        for entry in entries:
            if not identified(entry):
                return None
            signature = entry_identity(entry)
            if seen.setdefault(signature, entry['key']) != entry['key']:
                return None
            context = {k:v for k,v in entry.items()
                       if k not in ('key','path','label','component','operation','source')}
            if 'eventSource' in context:
                context['eventSource'] = location(context['eventSource'])
            if isinstance(context.get('facts'), list):
                context['facts'] = [dict(f, source=location(f['source']))
                                    if isinstance(f, dict) and 'source' in f else f
                                    for f in context['facts']]
            inputs.append(fingerprint([signature, context]))
        if len(set(inputs)) != len(inputs):
            return None
        if profile:
            data['profile'] = dict(profile, entries=sorted(inputs))
            if 'eventSource' in profile:
                data['profile']['eventSource'] = location(profile['eventSource'])
        for k in ('source','profileSource','verification'):
            if k in data:
                data[k] = location(data[k])
        if 'basis' in data:
            fields(data['basis'], 'promise at')
            data['basis'] = dict(data['basis'], at=location(data['basis']['at']))
        for k in ('guarantee', 'obligation'):
            if k in data and (k == 'guarantee' or aligned):
                require(isinstance(data[k], dict) and 'source' in data[k], 'Expected owner source')
                data[k] = dict(data[k], source=location(data[k]['source']))
        claims.append(fingerprint(data))
    return fingerprint(['owner-1', project, digest, sorted(claims)])


def describe(row):
    """Whitelist observation fields. No external links, owner decisions or previous keys."""
    names = ('scope target id aspect category status source cause consequence fix acceptance '
             'verification counterexample nextCheck gapAt priority level ceiling profileSource').split()
    out = {k:text(row[k]) for k in names if k in row}
    if row.get('identityIncomplete'):
        out['identityIncomplete'] = True
    for name,keys in [('basis','promise at'),('rootCause','boundary mechanism'),
                      ('guarantee','operation stage condition promise source'),
                      ('obligation','promise source')]:
        if name in row:
            item=row[name]
            require(isinstance(item,dict),'Invalid observation context')
            out[name]={k:text(item[k]) for k in keys.split() if k in item}
            if name == 'guarantee' and len(array(item.get('checks', []))) > 1:
                out[name]['checks'] = strings(item['checks'])
    profile=row.get('profile',{})
    require(isinstance(profile,dict),'Invalid observation profile')
    entries=[]
    for e in array(profile.get('entries',[])):
        require(isinstance(e,dict),'Invalid entry')
        entries.append({k:text(e[k]) for k in ('component','operation','label','source','path') if e.get(k)})
    if entries:
        out['entries']=entries
        if not all(map(identified, entries)):
            out['identityIncomplete'] = True
    return out


def observation(rows, *, numbered=False):
    metadata={'key','naturalKey','backlogKey','priorSubjects'}
    if not numbered:
        rows = map(stable_links, rows)
    return fingerprint(sorted(fingerprint({k:v for k,v in row.items() if k not in metadata})
                              for row in rows))


def record(raw,rows,subjects,revision):
    return dict(raw=raw,revision=revision,exact=observation(rows),evidence=[describe(r) for r in rows],
                subjects=[list(s) for s in sorted(subjects(rows)) if s[0]!='root'])


def sealed(data):
    return fingerprint({k:v for k,v in data.items() if k!='matchDigest'})


def prior_records(previous,subjects,key):
    if 'matches' in previous or 'matchDigest' in previous:
        require(previous.get('matchDigest')==sealed(previous),'Changed matched backlog')
        require(not previous['matches']['unsettled'],
                'Unresolved matches. Retry from the last settled backlog')
        # Older packets omitted the component in their display even when
        # the full observation in the backlog still identified the input.
        prior = dict(previous['matches']['records'])
    else:
        prior = None
    # Baselines can contain a merge. Compare its participants, not its title.
    visible=defaultdict(list)
    for item in array(previous.get('items')):
        for row in array(item.get('evidence')):
            require(isinstance(row,dict),'Expected earlier evidence')
            name=key(row.get('backlogKey'))
            if name.startswith('B-'):
                visible[name].append(row)
    records={name:record(name,rows,subjects,previous['revision']) for name,rows in visible.items()}
    if prior is not None:
        for name, current in records.items():
            require(name in prior and prior[name].get('exact') in
                    (current['exact'], observation(visible[name], numbered=True)),
                    'Missing or changed matching record')
            prior[name] = dict(prior[name], exact=current['exact'], evidence=current['evidence'])
        return prior
    for last in array(previous.get('history',{}).get('absent',[])):
        for member in last.get('members',[last]):
            name=key(member['key'])
            if name.startswith('B-') and name not in records:
                # Missing historical facts must never be guessed from a title.
                records[name]=dict(raw=name,revision=member['revision'],unavailable=True,
                                   subjects=[s for s in member['subjects'] if s[0] in ('check', 'entry', 'mapped')],
                                   evidence=[dict(title=member['title'])])
    return records


def packet(report,project,previous,current,questions,subjects,key):
    require(previous is not None,'Matching requires --previous')
    require(previous['digest']==report['digest'],'Compare matching catalog versions only')
    prior=prior_records(previous,subjects,key)
    # Automatic reuse requires one exact evidence match, including the
    # original natural key. No approximate match is an identity decision.
    index=defaultdict(list)
    for k,v in prior.items():
        if not v.get('unavailable'):
            index[fingerprint([v['raw'],v['exact']])].append(k)
    old={'P'+str(i):k for i,k in enumerate(sorted(prior),1)}
    labels={k:ref for ref,k in old.items()}
    aliases={}
    new={}
    jobs=[]
    same=[]
    for k in sorted(current):
        if not k.startswith('B-'):
            continue
        evidence=[describe(row) for row in current[k]]
        found=index.get(fingerprint([k,observation(current[k])]),[])
        if len(found)==1 and not any(r.get('identityIncomplete') for r in evidence):
            aliases[k]=found[0]
            same.append(labels[found[0]])
        elif prior:
            ref='N'+str(len(new)+1)
            new[ref]=k
            jobs.append(dict(ref=ref,kind='finding',evidence=evidence))
    if prior:
        for i,q in enumerate(questions):
            jobs.append(dict(ref='Q'+str(i+1),kind='question',evidence=[describe(q)]))
    # Do not duplicate the directory for each comparison. The token also
    # includes the private correspondence map and the exact owner context.
    visible={ref:dict(evidence=prior[k]['evidence'],revision=prior[k]['revision'],
                      unavailable=prior[k].get('unavailable',False))
             for ref,k in old.items()}
    view=dict(format=FORMAT,before=previous['revision'],after=report['revision'],
              prior=visible,reserved=same,jobs=jobs)
    view['token']=fingerprint([view,old,new,previous,report,project])
    return view,prior,old,new,aliases


def validate(view,reply):
    fields(reply,'token results','reviewer independent')
    require(reply['token']==view['token'],'Stale match review')
    if view['jobs'] or 'reviewer' in reply or 'independent' in reply:
        require(reply.get('independent') is True and text(reply.get('reviewer'))==reply['reviewer'],
                'Independent match review required')
    pending={j['ref']:j for j in view['jobs']}
    answers={}
    taken=set(view['reserved'])
    for v in array(reply['results']):
        require(isinstance(v,dict) and text(v.get('ref')) in pending and v['ref'] in pending,
                'Unknown or duplicate match response')
        job=pending.pop(v['ref'])
        choice=text(v.get('decision'))
        question=job['kind']=='question'
        require(choice==v['decision'] and choice in (('related','unrelated','unknown') if question
                else ('same','new','unknown')),'Invalid match decision')
        fields(v,'ref decision source'+(' prior' if choice in ('related','same') else '')+
               (' counterexample' if choice!='unknown' else ''))
        text(v['source'])
        if choice!='unknown':
            text(v['counterexample'])
        if choice=='related':
            refs=array(v['prior'])
            require(refs and all(text(p) in view['prior'] and p==text(p) for p in refs)
                    and len(set(refs))==len(refs),'Unknown or duplicate question target')
        if choice=='same':
            ref=text(v['prior'])
            require(ref==v['prior'] and ref in view['prior'] and ref not in taken,
                    'Expected a unique prior task')
            before=view['prior'][ref]
            require(not before['unavailable'],'Replay from the last observed backlog')
            def family(row):
                code=row['id']
                return row['scope'],('project/' if code.startswith('project/') else code)
            require(len({family(r) for r in before['evidence']+job['evidence']})==1,
                    'Incompatible rule or scope')
            taken.add(ref)
        answers[job['ref']]=v
    require(not pending,'Missing match decisions. Use unknown for a material gap')
    return answers


def resolve(prepared,reply,current,questions,project,subjects):
    view,prior,old,new,aliases=prepared
    answers=validate(view,reply)
    automatic=[dict(raw=k,key=dest) for k,dest in sorted(aliases.items())]
    actions={}
    related=defaultdict(list)
    decisions=[]
    held=[]
    # All decisions bind the original table. Resolve before changing keys.
    for ref in sorted(answers):
        v=answers[ref]
        choice=v['decision']
        note=dict(v)
        if ref in new:
            raw=new[ref]
            note['raw']=raw
            if choice=='same':
                aliases[raw]=old[v['prior']]
            elif choice=='unknown':
                held.append(dict(ref=ref,raw=raw,evidence=current[raw]))
                note['unresolved']=True
            else:
                actions[raw]=choice
        else:
            if choice=='related':
                note['keys']=[old[p] for p in v['prior']]
                for k in note['keys']:
                    related[k].append(int(ref[1:])-1)
            elif choice=='unknown':
                # A question with an unknown target could affect any proposed
                # correspondence or acceptance. Preserve it as a global hold.
                note['unresolved']=True
        decisions.append(note)
    # Reuse of an old natural ID for a different cause gets its own key.
    # Resolve all destinations simultaneously. Never chase chains of aliases.
    resolved={}
    records=dict(prior)
    withheld={x['raw'] for x in held}
    mapping={}
    for raw,rows in current.items():
        if raw in withheld:
            continue
        dest=aliases.get(raw,raw)
        if raw in actions and raw in prior:
            seed=['separate',project['id'],raw,observation(rows)]
            serial=0
            while dest in prior or dest in current or dest in resolved:
                dest='B-'+fingerprint([seed,serial])[:24]
                serial+=1
        require(dest not in resolved,'Two observations cannot take one key')
        mapping[raw]=dest
        if raw.startswith('I-'):
            resolved[dest]=rows
            continue
        inherited=prior.get(dest,{}).get('subjects',[])
        active=subjects(rows)
        prior_subjects=[s for s in inherited if tuple(s) not in active]
        copied=[]
        for row in rows:
            value=dict(row)
            if raw!=dest:
                value['naturalKey']=raw
            if prior_subjects:
                value['priorSubjects']=prior_subjects
            copied.append(value)
        resolved[dest]=copied
        records[dest]=record(raw,copied,subjects,view['after'])
    for v in decisions:
        if 'raw' in v and v['raw'] in mapping:
            v['key']=mapping[v['raw']]
    for k,indices in related.items():
        for index in indices:
            questions[index].setdefault('priorSubjects',[]).extend(records[k]['subjects'])
    unsettled=any(d.get('unresolved') for d in decisions)
    proofs={p['key'] for p in project.get('rechecks',[])}
    require(not proofs or (not unsettled and proofs.isdisjoint(related)),
            'Unresolved identity or question conflicts with acceptance')
    changed={dest for raw,dest in mapping.items() if raw!=dest}
    changed.update(v['key'] for v in decisions if v['decision']=='same')
    for group in project.get('merges',[]):
        if changed.intersection([group['into'],*group['from']]):
            require(group.get('review') or group.get('confirmation'),
                    'Review the changed merge participants')
    info=dict(format=FORMAT,token=view['token'],reviewer=reply.get('reviewer'),
              automatic=automatic,
              decisions=decisions,held=held,records=records,unsettled=unsettled)
    return resolved,info


def retired_decisions(previous,decisions):
    # Once superseded, an owner decision cannot be replayed by restoring a
    # stale project file. The previous report need not have kept it active.
    retired=defaultdict(set)
    history=previous.get('history',{})
    for section in (history,previous.get('matches',{})):
        require(isinstance(section, dict) and isinstance(section.get('retiredDecisions', {}), dict),
                'Invalid owner history')
        for name,hashes in section.get('retiredDecisions',{}).items():
            retired[name].update(text(h) for h in array(hashes))
    def bindings():
        for item in previous['items']:
            if item.get('lastDecision'):
                fields(item['lastDecision'], 'key content')
                yield item['key'],item['lastDecision']['key']
            elif item.get('decision'):
                yield item['key'],fingerprint(item['decision'])
        for entry in history.get('absent',[])+history.get('mergedDecisions',[]):
            if 'decisionHash' in entry:
                yield entry['key'],entry['decisionHash']
    for name,old in bindings():
        if name in decisions and fingerprint(decisions[name])!=old:
            retired[name].add(old)
    return {name:sorted(hashes) for name,hashes in retired.items()}


def describe_review(info):
    yield 'Сверка причин', ('Точное совпадение · '+str(len(info['automatic']))+
                            ' · Решений проверяющего · '+str(len(info['decisions'])))
    if info['unsettled']:
        yield 'Предварительный результат', 'Передача приостановлена. Повторите сверку с последним согласованным срезом.'
    labels=dict(same='Прежняя причина',new='Новая причина',unknown='Уточнить соответствие',
                related='Вопрос к задаче',unrelated='Отдельный вопрос')
    for v in info['decisions']:
        parts=[v['ref']]
        if 'raw' in v:
            parts.append(v['raw'])
        if v.get('key') and v['key']!=v['raw']:
            parts.append('→ '+v['key'])
        parts.extend(v.get('keys',[]))
        parts.append(v['source'])
        if v.get('counterexample'):
            parts.append(v['counterexample'])
        yield labels[v['decision']], ' · '.join(parts)
    for item in info['held']:
        for row in item['evidence']:
            yield 'Вне передачи', ' · '.join([item['ref'],row['source'],row['cause'],row['consequence']])
