"""Build portable local planning artifacts from a projected audit report."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
from html import escape
import re

from assessment import array, fields, obligations, require, strings, text
from discovery import fingerprint
import handoff as review_queue
import continuity
import flow_sources
import review_status

FORMAT = 'praxislint-backlog-1'
STATES = {'accepted': 'Принято в работу', 'deferred': 'Отложено',
          'accepted-risk': 'Риск принят', 'rejected': 'Отклонено'}
LANES = {'review': 'Пересмотреть решение', 'accepted': STATES['accepted'],
         'proposed': 'Предложения для обсуждения', 'deferred': STATES['deferred'],
         'accepted-risk': STATES['accepted-risk'], 'rejected': STATES['rejected']}
DETAILS = 'cause consequence fix acceptance'
QUALITY = 'supported minimal testable priority rule'
NO_QUALITY_REVIEW = 'Нет полной независимой проверки качества'
INCOMPLETE_MERGE = 'Не все ключи для объединения найдены'


def key(value):
    require(re.fullmatch(r'B-[a-f0-9]{24}|I-[A-Za-z0-9][A-Za-z0-9._-]*', text(value))
            and value.strip() == value, 'Invalid backlog key')
    return value


def unique(rows, field='key'):
    by_key = {}
    for row in array(rows):
        require(isinstance(row, dict), 'Expected backlog object')
        name = key(row.get(field))
        require(name not in by_key, f'Duplicate backlog key {name}')
        by_key[name] = row
    return by_key


def validate_recheck(proof):
    fields(proof, 'key content revision checks')
    key(proof['key'])
    text(proof['content'])
    text(proof['revision'])
    covered = set()
    for check in array(proof['checks']):
        fields(check, 'acceptance result source observed', 'backlogKey')
        require(check['result'] == 'PASS', 'Expected successful acceptance')
        text(check['source'])
        text(check['observed'])
        pair = key(check.get('backlogKey', proof['key'])), text(check['acceptance'])
        require(pair not in covered, 'Duplicate acceptance result')
        covered.add(pair)
    require(covered, 'Expected acceptance evidence')
    return covered


def validate_project(project):
    fields(project, 'id', 'stage constraints asOf signals evidence initiatives merges decisions links rechecks')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', text(project['id']))
            and project['id'] == project['id'].strip(), 'Expected stable ASCII project id')
    if 'stage' in project:
        text(project['stage'])
    if 'asOf' in project:
        require(date.fromisoformat(text(project['asOf'])).isoformat() == project['asOf'],
                'Expected asOf YYYY-MM-DD')
    for field in ('constraints', 'signals', 'evidence'):
        if field in project:
            require(strings(project[field]) == project[field], f'Invalid {field}')
    for proof in unique(project.get('rechecks', [])).values():
        validate_recheck(proof)
    for name, item in unique(project.get('initiatives', [])).items():
        fields(item, 'key title source ' + DETAILS)
        require(name.startswith('I-'), 'Initiative keys start with I-')
        for value in item.values():
            text(value)

    members, aliases = set(), set()
    for name, group in unique(project.get('merges', []), 'into').items():
        fields(group, 'into from reason', 'review confirmation')
        review_queue.validate(group)
        if 'review' in group:
            text(group['review'])
        text(group['reason'])
        others = strings(group['from'])
        require(others and others == group['from'], 'Expected merge sources')
        require(name not in others and not members.intersection([name, *others]),
                'Use disjoint merges with a single canonical key')
        members.update([name, *map(key, others)])
        aliases.update(others)

    for name, decision in unique(project.get('decisions', [])).items():
        fields(decision, 'key status owner reason cost benefit horizon review triggers', 'due compensation scope')
        require(name not in aliases, 'Put the owner decision on the canonical key')
        for field, value in decision.items():
            if field != 'triggers':
                text(value)
        status = decision['status']
        require(status in STATES, 'Unknown decision')
        if 'scope' in decision:
            require(re.fullmatch('[0-9a-f]{64}', decision['scope']), 'Expected the ownerScope of this item')
        if status == 'accepted-risk':
            text(decision.get('compensation'))
        for field in ('due', 'review'):
            if field in decision:
                value = decision[field]
                require(date.fromisoformat(value).isoformat() == value, 'Expected YYYY-MM-DD')
        triggers = strings(decision['triggers'])
        require(triggers == decision['triggers'] and (triggers or status not in ('deferred', 'accepted-risk')),
                'Declare explicit review triggers')
    seen = set()
    for link in array(project.get('links', [])):
        fields(link, 'key ref')
        pair = (key(link['key']), text(link['ref']))
        require(pair not in seen, 'Duplicate backlog link')
        seen.add(pair)


def entry_keys(row):
    # Inventory numbers, job keys, file line numbers and prose vary between audits.
    paths = [(e['operation'], e['label'], e['source'])
             for e in map(continuity.entry_address, continuity.entries(row))]
    require(len(paths) == len(row['paths']), 'Expected audit path descriptions')
    return sorted(paths)


def input_identity(row):
    return tuple(sorted(continuity.entry_identity(e) for e in row.get('profile',{}).get('entries',[])))


def finding_key(project, row):
    paths = entry_keys(row)
    identity = [project, row['scope'], row['target'], row['id'], paths]
    if 'guarantee' in row:
        from guarantees import identity as guarantee_identity
        fields(row['guarantee'],'operation stage condition promise source checks')
        identity.append(guarantee_identity(row['guarantee']))
    elif 'aspect' in row:
        identity.append(text(row['aspect']))
    return 'B-' + fingerprint(identity)[:24]


def root_cause(row):
    if row.get('pendingObligations') and 'independentReview' in row:
        # A past review may connect an open question to another action.
        # It cannot supply a current verdict.
        row = row['independentReview']
        require(isinstance(row, dict), 'Expected historical review')
    if 'rootCause' in row:
        root = row['rootCause']
        fields(root, 'boundary mechanism')
        require(all(text(value) == value for value in root.values()), 'Noncanonical root cause')
        return text(root['boundary']), text(root['mechanism'])


def candidates(report, project, ambiguous=None):
    findings, items, questions = {}, {}, []
    if ambiguous is None:
        ambiguous = continuity.ambiguities(report)
    for row in continuity.bind_checks(report['checks'], ambiguous):
        require(isinstance(row, dict), 'Expected audit check')
        require('priorSubjects' not in row and 'naturalKey' not in row,
                'Match metadata belongs to the backlog only')
        for field in ('id', 'scope', 'target', 'status', 'category', 'source'):
            text(row.get(field))
        strings(row.get('paths'))
        root = root_cause(row)
        custom = row['id'].startswith('project/')
        require(type(row.get('challenge', False)) is bool, 'Expected boolean challenge')
        if custom:
            require('obligation' not in row, 'Project contracts use basis only')
            from depth import location
            require(re.fullmatch('project/[a-z][a-z0-9-]{0,62}', row['id']) and row['paths']
                    and row['scope'] == 'operation', 'Expected an operation contract')
            if 'gapAt' in row:
                require(row['status']=='UNKNOWN' and not row.get('decision') and
                        not set(row).intersection(('basis','challenge','verification','quality',
                                                   'rootCause','revisionNeeds','amendment','heldBy')),
                        'Expected an open project question')
                location(row['gapAt'])
                entry_keys(row)
                require([entry.get('key') for entry in row['profile']['entries']]==row['paths'],
                        'Missing or inconsistent project question entries')
            else:
                fields(row.get('basis'), 'promise at')
                text(row['basis']['promise'])
                location(row['basis']['at'])
        else:
            require('basis' not in row and 'gapAt' not in row, 'Unexpected project contract')
            if 'obligation' in row:
                obligations([row['obligation']], [row['id']])
        if 'verification' in row:
            text(row.get('decision'))
            text(row['verification'])
        status, kind = row['status'], row['category']
        if status in ('UNKNOWN', 'PARTIAL'):
            require(kind == 'question' and not set(DETAILS.split() + ['priority']).intersection(row),
                    'Expected audit question')
            text(row.get('nextCheck'))
            questions.append(row)
            continue
        if custom:
            require(status == 'FAIL' and kind in ('risk', 'defect') and row.get('challenge'),
                    'Expected a reviewed project finding')
        if (status == 'PASS' and kind in ('observation', 'strength')) or (status == 'N/A' and kind == 'excluded'):
            continue
        require((status == 'FAIL' and kind in ('risk', 'defect', 'recommendation'))
                or (status == 'PASS' and kind == 'opportunity'), 'Unexpected audit category')
        for field in DETAILS.split():
            text(row.get(field))
        priority = row.get('priority')
        require(priority in ('P0', 'P1', 'P2', 'P3'), 'Invalid priority')
        require(kind != 'opportunity' or priority == 'P3', 'Expected P3 for opportunity')
        require(kind != 'recommendation' or priority in ('P2', 'P3'), 'Expected P2/P3 for recommendation')
        if priority in ('P0', 'P1') or kind in ('recommendation', 'opportunity') or row.get('challenge'):
            require(row.get('decision') == 'confirmed', 'Use a projected audit export')
            text(row.get('verification'))
        if row.get('challenge'):
            text(row.get('counterexample'))
            fields(row.get('quality'), QUALITY)
            require(all(ok is True for ok in row['quality'].values()), 'Incomplete quality review')
        require(row.get('decision', '') in ('', 'confirmed') and 'heldBy' not in row,
                'Unverified action')
        require(not root or row.get('challenge'), 'Root cause requires independent review')
        name = finding_key(project['id'], row)
        # An independent trace may confirm the same finding. Keep both sources.
        effect = tuple(text(row[k]) for k in ('category', 'cause', 'consequence'))
        if root:
            effect += root
        findings.setdefault(name, {}).setdefault(effect, {}).setdefault(input_identity(row), []).append(row)
    for anchor, variants in findings.items():
        for effect, inputs in variants.items():
            for identity, checks in inputs.items():
                # Preserve existing B keys unless two inputs collide under
                # the old tuple (operation, label, source).
                if len(inputs) > 1:
                    name = 'B-' + fingerprint([anchor, effect, identity])[:24]
                else:
                    name = anchor if len(variants) == 1 else 'B-' + fingerprint([anchor, effect])[:24]
                require(name not in items, 'Ambiguous finding key')
                items[name] = checks
    for row in project.get('initiatives', []):
        items[row['key']] = [dict(row, category='initiative')]
    return items, questions


def review_reasons(decision, project):
    reasons = []
    if decision:
        if not project.get('asOf'):
            reasons.append('Для проверки срока нужна дата asOf')
        elif decision['review'] <= project['asOf']:
            reasons.append('Наступила дата пересмотра')
        for signal in decision['triggers']:
            if signal in project.get('signals', []):
                reasons.append('Сработало условие · ' + signal)
    return reasons


def previous_items(previous, project_id):
    if previous is None:
        return {}
    require(isinstance(previous, dict) and previous.get('format') == FORMAT
            and previous.get('project') == project_id, 'Expected a previous backlog for this project')
    text(previous.get('revision'))
    text(previous.get('digest'))
    old = unique(previous.get('items'))
    for item in old.values():
        text(item.get('title'))
        text(item.get('content'))
        if item.get('decision'):
            text(item.get('decisionContent'))
    return old


def subjects(rows):
    """Use conservative matches for uncertainty, never to merge findings."""
    result = set()
    for row in rows:
        require(isinstance(row, dict), 'Expected evidence object')
        if row.get('category') != 'initiative':
            result.add(('check', *(text(row.get(k)) for k in ('scope', 'target', 'id'))))
        for subject in array(row.get('priorSubjects',[])):
            values=tuple(text(s) for s in array(subject))
            require(values and (values[0],len(values)) in (('check',4),('entry',5),('mapped',7)),
                    'Invalid prior subject')
            result.add(values)
        # A local question can refer to the same contract under a second
        # reviewer's label. Hold the task for review without merging it.
        if row.get('id','').startswith('project/') and 'profile' in row:
            for operation,label,source in entry_keys(row):
                result.add(('entry',operation,label,'@'+source,row['id']))
        elif row.get('category') != 'initiative':
            # A question does not need to propose a remedy. Preserve its
            # binding even when another author labels the same path differently.
            for entry in continuity.entries(row):
                if continuity.identified(entry):
                    e = continuity.entry_address(entry)
                    result.add(('mapped', row['scope'], e['component'], e['operation'],
                                e['label'], '@'+e['source'], row['id']))
        root = root_cause(row)
        if root:
            result.add(('root', *root))
    return result


def amendment_holds(items):
    """A separate approval per observation cannot settle divergent edits to the same effect."""
    confirmed = {item['key'] for item in items if (item['merge'] or {}).get('confirmation')}
    duplicates = defaultdict(list)
    for item in items:
        for row in item['evidence']:
            if row.get('category') != 'initiative':
                duplicates[review_queue.effect_identity(row)].append((item['key'],row))
    held = set()
    for group in duplicates.values():
        if len(group)<2 or not any('originalAction' in row.get('amendment',{}) for _,row in group):
            continue
        keys = {k for k,_ in group}
        # An independent merge binds all acceptance checks to one edit.
        # Different remedies still need a decision about the implementation.
        if len(keys) == 1 and keys <= confirmed and len(set(review_queue.work_groups(r for _,r in group).values())) == 1:
            continue
        if len(keys)>1 or len({(r['fix'],r['acceptance']) for _,r in group})>1:
            held.update(keys)
    return held


def handoff(items, questions):
    groups = defaultdict(list)
    pending = defaultdict(list)
    uncertain = subjects(questions)
    divergent = amendment_holds(items)
    for index, row in enumerate(questions):
        root = root_cause(row)
        if root:
            pending[root].append(index)
    for item in items:
        rows = item['evidence']
        blockers = []
        if not all(row.get('challenge') for row in rows):
            blockers.append(NO_QUALITY_REVIEW)
        elif any(row.get('identityIncomplete') for row in rows):
            blockers.append('Уточните входы и состав проверок гарантии')
        if item['key'] in divergent:
            blockers.append('Сверьте повторы одного эффекта и согласуйте общую правку и приёмку')
        if subjects(rows) & uncertain:
            blockers.append('Остались вопросы по проверке или первопричине')
        if item['merge'] and item['merge'].get('review'):
            blockers.append(item['merge']['review'])
        if INCOMPLETE_MERGE in item['reviewReasons']:
            blockers.append(INCOMPLETE_MERGE)
        item.update(readyForHandoff=not blockers, handoffBlockers=blockers)
        for root in set(map(root_cause, rows)) - {None}:
            groups[root].append(item['key'])
    # A common cause is a review lead, never permission to submit duplicate
    # tasks or silently discard a distinct manifestation.
    overlaps={key for keys in groups.values() if len(keys)>1 for key in keys}
    for item in items:
        if item['key'] in overlaps:
            item['handoffBlockers'].append('Сверить другие карточки с этой первопричиной')
            item['readyForHandoff']=False
    return [dict(boundary=b, mechanism=m, keys=sorted(keys), questions=pending[b, m])
            for (b, m), keys in sorted(groups.items()) if len(keys) > 1 or pending[b, m]]


def content_id(evidence, *, legacy=False):
    dimensions = ('backlogKey category priority title ' + DETAILS).split()
    if any('rootCause' in e or 'basis' in e for e in evidence):
        dimensions.extend(['rootCause','basis'])
    if any('obligation' in e for e in evidence):
        dimensions.append('obligation')
    if any('guaranteeMembers' in e for e in evidence):
        dimensions.append('guaranteeMembers')
    def values(row):
        data={k:row.get(k) for k in dimensions}
        if 'naturalKey' in row:
            data['backlogKey']=[data['backlogKey'],key(row['naturalKey'])]
        if data.get('basis'):
            basis=data['basis']
            data['basis']=dict(basis,at=re.sub(r':\d+$','',basis['at']))
        values = [data[k] for k in dimensions]
        if not legacy and row.get('paths'):
            values.append(input_identity(row))
        return values
    return fingerprint(sorted({fingerprint(values(row)) for row in evidence}))


def bind_owner(previous, before, evidence, content, context, decision, retired, aligned):
    """Preserve an existing binding, never infer consent from a reused B key."""
    project, digest = context
    scope = continuity.owner_scope(project, digest, evidence)
    needs_scope = any(row['category'] != 'initiative' for row in evidence)
    binding = (before or {}).get('lastDecision')
    if before and before.get('decision'):
        active = dict(key=fingerprint(before['decision']), content=before['decisionContent'])
        require(binding is None or binding == active, 'Inconsistent previous owner decision')
        binding = active
    if binding is not None:
        fields(binding, 'key content')
        text(binding['key'])
        text(binding['content'])
    changed = False
    if before and (binding or decision):
        old = array(before.get('evidence'))
        legacy = 'ownerScope' not in before
        old_scope = continuity.owner_scope(project, previous['digest'], old)
        same = scope and old_scope == scope
        if not same and aligned and scope and old_scope:
            # Only an explicit independent same may prove an obligation
            # moved within the same file. All other fields must still agree.
            same = (continuity.owner_scope(project, previous['digest'], old, aligned=True)
                    == continuity.owner_scope(project, digest, evidence, aligned=True))
        changed = (not same or before.get('ownerScope', old_scope) != old_scope
                   or before['content'] != content_id(old, legacy=legacy))
        if binding:
            # An old comparison may itself have inherited a decision from a
            # different component. Only the direct baseline can be migrated.
            valid = (not changed and binding['content'] == before['content']
                     and (not legacy or (before.get('decision') and before.get('change') == 'baseline'
                          and previous.get('comparison', {}).get('previous') is None)))
            binding = dict(binding, content=content if valid else 'unmatched')
    if not decision:
        return scope, None, binding, None
    identity = fingerprint(decision)
    reason = None
    if not scope:
        reason = 'Уточните компонент и источник каждого входа перед согласованием'
    elif previous and not before:
        reason = 'Сверьте решение владельца после пропуска задачи'
    elif identity in retired:
        reason = 'Предъявлено заменённое решение владельца'
    elif changed and binding:
        reason = 'Изменились объект, основание или содержание задачи. Повторите согласование с владельцем'
    elif binding and binding['key'] == identity:
        if binding['content'] != content:
            reason = 'Прежняя привязка решения не подтверждена. Обновите решение с владельцем'
    elif (needs_scope or 'scope' in decision) and decision.get('scope') != scope:
        reason = 'Сверьте задачу с владельцем и укажите в решении scope из текущего ownerScope'
    value = 'unmatched' if reason else content
    return scope, value, dict(key=identity, content=value), reason


def remedy_inputs(row):
    """Local path numbers cannot identify an input across revisions."""
    entries = continuity.entries(row)
    if entries and all(map(continuity.identified, entries)):
        for entry in entries:
            yield fingerprint([row['scope'], continuity.entry_address(entry)])
    else:
        yield fingerprint([row['scope'], row['target']])


def acceptance_links(rows, *, extents=False):
    # Keep the local hashes too. A suspended projection intentionally
    # withholds its proposed fix and cannot reconstruct a portable one.
    for row in rows:
        if row['category'] == 'initiative':
            continue
        local = fingerprint(review_queue.legacy_subject(row))
        work = review_queue.same_work(row)[2]
        effect = fingerprint(review_queue.effect_identity(row))
        location = review_queue.cited_addresses(row['source']) or row['source']
        action = fingerprint([text(row['fix']), location])
        impact = fingerprint([text(row['cause']), text(row['consequence'])])
        # A version-2 question can still be compared exactly if its local
        # label and addressing have not changed.
        prior = (fingerprint(review_queue.legacy_subject(row, version=2)),
                 review_queue.same_work(row, version=2)[2],
                 fingerprint(review_queue.effect_identity(row, version=2)))
        for anchor in remedy_inputs(row):
            yield ('remedy', 'address', anchor, local, work, effect, action, impact, *prior)
            if extents:
                yield ('remedy', 'extent', anchor, action, fingerprint(text(row['fix'])), row['source'])


def open_remedies(current, questions, claims):
    """Index unresolved work once. A match can only withhold a recheck."""
    pending = defaultdict(list)
    for rows in current.values():
        for row in rows:
            for _, _, anchor, _, _, _, action, impact, *_ in acceptance_links([row]):
                bindings = {('action', action), ('impact', impact)}
                pending[anchor].append((None, None, bindings, fingerprint(text(row['fix'])), row['source']))
    for row in questions:
        links = list(review_queue.withheld(row, claims, historical=True))
        if not links:
            continue
        version = row.get('withheldWorkVersion')
        local = fingerprint(review_queue.legacy_subject(row, version=version))
        # An old or ambiguous projection only establishes the input.
        bindings = {(link[-2], link[-1]) for link in links if len(link)==6}
        for anchor in remedy_inputs(row):
            pending[anchor].append((version, local, bindings, None, row['source']))
    return pending


def unresolved_remedy(prior, pending, affected):
    extents = defaultdict(list)
    for link in affected:
        if link[:2] == ('remedy', 'extent'):
            require(len(link)==6, 'Invalid prior work extent')
            extents[link[2:4]].append(link[4:])
    for link in prior:
        anchor, action, impact = link[2], link[6], link[7]
        for version, other, bindings, fix, source in pending.get(anchor, []):
            local, work, effect = link[8:] if version == 2 else link[3:6]
            identities = {('work', work), ('effect', effect), ('action', action), ('impact', impact)}
            # After renumbering a withheld local hash no longer rules out
            # the original remedy. Re-export after settling the objection.
            if other not in (None, local) or not bindings or bindings.intersection(identities):
                return True
            # Older gaps cannot exclude a supplemental citation. A hidden
            # proposal can be distinguished by its digest only at equal sites.
            sites = extents[anchor,action]
            require(sites, 'Missing prior work extent. Replay from the last observed backlog')
            for proposal, at in sites:
                if fix is None:
                    sites_now = review_queue.cited_addresses(at)
                    if sites_now == review_queue.cited_addresses(source):
                        # A saved gap does not identify its address parser.
                        # Equal coordinates today need not mean equal old hashes.
                        if any(sites_now != review_queue.cited_addresses(at, historical=v) for v in (3,4,5)):
                            return True
                        continue
                if fix in (None, proposal) and review_queue.overlap(at, source):
                    return True
    return False


def snapshot(item, revision):
    rows = array(item.get('evidence'))
    require(rows and all(isinstance(r, dict) for r in rows), 'Missing previous evidence')
    criteria = sorted({(key(r.get('backlogKey')), text(r.get('acceptance'))) for r in rows})
    entry = dict(key=item['key'], title=item['title'], content=item['content'], revision=revision,
                 criteria=[list(pair) for pair in criteria],
                 subjects=[list(pair) for pair in sorted(subjects(rows).union(acceptance_links(rows, extents=True)))])
    inputs = continuity.input_addresses(rows)
    for row in rows:
        if 'guaranteeMembers' in row:
            fields(row['guaranteeMembers'], 'identity inputs')
            inputs.update(strings(row['guaranteeMembers']['inputs']))
    entry['inputs'] = sorted(inputs)
    if any(row.get('identityIncomplete') for row in rows):
        entry['identityIncomplete'] = True
    if item.get('merge'):
        grouped=defaultdict(list)
        for row in rows:
            grouped[row['backlogKey']].append(row)
        entry['members']=[]
        for name,evidence in sorted(grouped.items()):
            member=dict(key=name,title=evidence[0].get('title') or evidence[0]['cause'],
                        content=content_id(evidence),evidence=evidence)
            entry['members'].append(snapshot(member,revision))
    if item.get('decision'):
        entry['decisionHash'] = fingerprint(item['decision'])
    elif item.get('lastDecision'):
        fields(item['lastDecision'], 'key content')
        entry['decisionHash'] = text(item['lastDecision']['key'])
    return entry


def retain_missing(previous,old,current,absent):
    """Preserve per-member obligations when only part of a merge returns."""
    for name, before in old.items():
        if name not in current:
            absent[name] = snapshot(before, previous['revision'])
        elif before.get('merge'):
            # The canonical key is present but a member may have dropped out.
            entry=snapshot(before,previous['revision'])
            for member in entry['members']:
                if member['key'] not in current:
                    absent[member['key']]=member
    # A gap followed by only part of a merged finding has the same
    # obligations as a direct split. Do not discard the absent members.
    for name,last in list(absent.items()):
        if 'fixed' in last:
            continue
        checks=defaultdict(list)
        for pair in array(last.get('criteria')):
            require(len(array(pair))==2,'Invalid acceptance criterion')
            checks[key(pair[0])].append(pair)
        keys=set(checks)
        if not (keys & current.keys()) or keys <= current.keys():
            continue
        members=unique(last.get('members',[]))
        require(set(members)==keys and name in keys,
                'Missing merged history. Rebuild the gap from the last complete backlog')
        for member,entry in members.items():
            require(entry.get('revision')==last.get('revision') and
                    entry.get('criteria')==checks[member]
                    and 'fixed' not in entry and 'members' not in entry,
                    'Invalid merged history')
            if name==member and 'decisionHash' in last:
                entry=dict(entry,decisionHash=last['decisionHash'])
            absent[member]=entry


def merged_decisions(history,current,old,visible,hidden_absent):
    # A merge hides aliases from items. Retain their decision fingerprints
    # through later merges and absences, without inheriting owner approval.
    hidden={}
    for binding in array(history.get('mergedDecisions',[])):
        fields(binding,'key decisionHash')
        name=key(binding['key'])
        require(name not in hidden,'Duplicate merged decision')
        hidden[name]=text(binding['decisionHash'])
    for name in current.keys()-visible.keys():
        before=old.get(name,{})
        if before.get('decision'):
            hidden[name]=fingerprint(before['decision'])
        elif before.get('lastDecision'):
            hidden[name]=text(before['lastDecision'].get('key'))
    hidden.update(hidden_absent)
    for name in hidden.keys() & visible.keys():
        identity=hidden.pop(name)
        item=visible[name]
        if not item['decision']:
            item['lastDecision']=dict(key=identity,content='unmatched')
    return hidden


def criteria_of(last):
    criteria=set()
    for pair in array(last['criteria']):
        require(len(array(pair))==2,'Invalid acceptance criterion')
        criteria.add((key(pair[0]),text(pair[1])))
    require(last['key'] in {k for k,_ in criteria},'Missing original acceptance criterion')
    return criteria


def criterion_location(previous, pair):
    """Locate a missing pair in the input, before snapshots sort and deduplicate it."""
    for i, item in enumerate(previous['items']):
        for j, row in enumerate(item['evidence']):
            if (row.get('backlogKey') == pair[0] and isinstance(row.get('acceptance'), str)
                    and row['acceptance'].strip() == pair[1]):
                return f'items[{i}].evidence[{j}]'
    for i, entry in enumerate(previous.get('history', {}).get('absent', [])):
        if 'fixed' in entry:
            continue
        for j, (member, criterion) in enumerate(entry['criteria']):
            if member == pair[0] and isinstance(criterion, str) and criterion.strip() == pair[1]:
                return f'history.absent[{i}].criteria[{j}]'
    return 'items[].evidence or history.absent[].criteria'


def validate_acceptance(last,criteria):
    prior=last['fixed']
    require(validate_recheck(prior)==criteria and prior['key']==last['key']
            and prior['content']==last['content'] and prior['revision']!=last['revision'],
            'Invalid previous acceptance')


def compare(previous, old, items, current, questions, project, revision, checks, ambiguous=(), claims=None):
    """Carry unresolved absences and successful rechecks across partial snapshots."""
    history = (previous or {}).get('history', {})
    require(isinstance(history, dict), 'Invalid backlog history')
    absent = unique(history.get('absent', []))
    events = list(array(history.get('events', [])))
    retain_missing(previous,old,current,absent)
    # A prior acceptance can be hidden under a different aggregate. Recheck
    # recurrence when its original unit of work becomes visible again.
    pending={}
    for last in array(history.get('mergedReturns',[])):
        fields(last,'key content title revision subjects criteria fixed','members decisionHash inputs')
        identity=key(last['key']),text(last['content'])
        require(identity not in pending,'Duplicate pending acceptance')
        validate_acceptance(last,criteria_of(last))
        pending[identity]=last
    # The earlier proof is a possible recurrence. The most recent
    # observation still owns its individual missing-member obligations.
    for name,before in old.items():
        if 'pendingReturn' not in before:
            continue
        last=before['pendingReturn']
        require(isinstance(last,dict) and 'fixed' in last and last.get('key')==name
                and last.get('content')==before['content'],'Invalid pending recurrence')
        validate_acceptance(last,criteria_of(last))
        pending[name,last['content']]=last
    proofs = unique(project.get('rechecks', []))
    require(proofs.keys() <= absent.keys(), 'Recheck needs a previously observed, absent task')
    # A PASS is absent from the work queue, but a disputed source on
    # that same check still prevents accepting a previously reported fix.
    linked = {k for q in questions if q['id'].startswith('location/') and q.get('flow')
              for k in q.get('evidenceKeys', [])}
    uncertain = subjects(questions) | subjects(r for r in checks if r.get('key') in linked)
    active = subjects(r for rows in current.values() for r in rows)
    pending_work = open_remedies(current, questions, claims) if proofs else {}
    live_contracts={s[-1] for s in active | uncertain
                    if s[0]=='check' and s[-1].startswith('project/')}
    fixed, returned, missing = [], [], []
    visible = {i['key']: i for i in items}
    hidden_absent={}
    for name, last in sorted(list(absent.items())):
        fields(last, 'key title content revision criteria subjects',
               'fixed decisionHash members inputs identityIncomplete')
        for field in ('title', 'content', 'revision'):
            text(last[field])
        criteria=criteria_of(last)
        members={k for k,_ in criteria}
        if 'fixed' in last:
            validate_acceptance(last,criteria)
        identity=name,last['content']
        if name in proofs:
            proof = proofs[name]
            if ambiguous and 'inputs' not in last and any(k.startswith('B-') for k in members):
                raise ValueError('Missing prior inputs. Replay from the last observed backlog')
            require(not last.get('identityIncomplete') and
                    not set(strings(last.get('inputs', []))).intersection(ambiguous),
                    'Ambiguous input or guarantee. Reconcile before acceptance')
            require(name not in current and not members.intersection(current) and 'fixed' not in last,
                    'Recheck conflicts with a finding or a prior acceptance')
            require(proof['revision'] == revision and text(last['revision']) != revision,
                    f'Stale acceptance evidence for {name}: revision must match the current report '
                    'and differ from the original observation')
            require(proof['content'] == last['content'],
                    f'Stale acceptance evidence for {name}: check content in --previous')
            covered = validate_recheck(proof)
            if covered != criteria:
                missing, extra = criteria - covered, covered - criteria
                message = (f'Recheck every original acceptance criterion for {name}: '
                           f'missing={len(missing)}, extra={len(extra)}')
                if missing:
                    pair = min(missing)
                    location = criterion_location(previous, pair)
                    message += f'. Missing pair for backlogKey={pair[0]} at --previous {location}'
                if extra:
                    for i, row in enumerate(proof['checks']):
                        if (row.get('backlogKey', name), row['acceptance'].strip()) in extra:
                            message += f'. Extra pair in checks[{i}]'
                            break
                raise ValueError(message)
            affected = {tuple(map(text, array(s))) for s in array(last['subjects'])}
            require(not (active | uncertain).intersection(affected),
                    'An unresolved check conflicts with acceptance')
            links = [s for s in affected if s[:2]==('remedy','address')]
            require(all(len(link)==11 for link in links), 'Invalid prior remedy')
            require(not unresolved_remedy(links, pending_work, affected),
                    'An unresolved remedy conflicts with acceptance')
            if not any(s[0]=='mapped' for s in affected) and last.get('inputs'):
                rules = {s[-1] for s in affected if s[0]=='check' and not s[-1].startswith('project/')}
                related = [r for rows in current.values() for r in rows if r.get('id') in rules]
                related.extend(q for q in questions if q['id'] in rules)
                require(not set(last['inputs']).intersection(continuity.input_addresses(related)),
                        'An unresolved check conflicts with acceptance. Replay the last observed backlog')
            if not links:
                # A gap written before remedy links cannot distinguish two
                # implementations on the same object under different rules.
                prior = {s[1:3] for s in affected if s[0]=='check'}
                live_inputs = continuity.input_addresses(
                    [r for rows in current.values() for r in rows] + questions)
                require(not set(last.get('inputs', [])).intersection(live_inputs)
                        and not any(s[0]=='check' and s[1:3] in prior for s in active | uncertain),
                        'Missing prior work identity. Replay from the last observed backlog')
            # Old snapshots of already missing tasks lack entry evidence.
            # A different target name cannot prove that the contract differs.
            prior_ids={s[-1] for s in affected if s and s[0]=='check'}
            anchored={s[-1] for s in affected if len(s)==5 and s[0]=='entry'}
            require(not (prior_ids - anchored).intersection(live_contracts),
                    'Missing prior entry. Replay from the last report containing the task')
            pending.pop(identity,None)
            absent[name] = dict(last, fixed=proof)
            fixed.append(proof)
            events.append(dict(event='fixed', **proof))
        elif name in current:
            del absent[name]
            item = visible.get(name)
            if 'fixed' in last:
                # Approval belongs to the owner history, not to an old acceptance.
                pending[identity]={k:v for k,v in last.items() if k!='decisionHash'}
            if not item:
                if 'decisionHash' in last:
                    hidden_absent[name]=text(last['decisionHash'])
                continue
            if 'decisionHash' in last and not item['decision'] and not item.get('lastDecision'):
                item['lastDecision'] = dict(key=text(last['decisionHash']), content='unmatched')
            if name not in old:
                item['change'] = 'changed' if item['content'] != last['content'] else 'reobserved'
        elif 'fixed' not in last:
            missing.append(dict(key=name, title=last['title']))
    for name,item in visible.items():
        last=pending.pop((name,item['content']),None)
        if last is None:
            continue
        if not item['readyForHandoff'] or revision in (last['fixed']['revision'],last['revision']):
            item['pendingReturn']=last
        else:
            item['change']='returned'
            event=dict(key=name,content=item['content'],revision=revision,
                       fixedAt=last['fixed']['revision'])
            returned.append(event)
            events.append(dict(event='returned',**event))
    hidden=merged_decisions(history,current,old,visible,hidden_absent)
    result=dict(absent=list(absent.values()), events=events)
    if ambiguous:
        result['ambiguousEntries'] = sorted(ambiguous)
    if pending:
        result['mergedReturns']=[pending[k] for k in sorted(pending)]
    if hidden:
        result['mergedDecisions']=[dict(key=k,decisionHash=hidden[k]) for k in sorted(hidden)]
    return result, missing, fixed, returned


def explain_holds(items, questions, reviews):
    """Describe completed gates without changing the outcome or the evidence."""
    groups = {g['ref']:g for g in reviews}
    for item in items:
        if item['readyForHandoff']:
            continue
        steps = []
        indices = set()
        for ref in item['reviewRefs']:
            group = groups[ref]
            indices.update(group['questions'])
            peers = [m['key'] for m in group['members'] if m['key'] != item['key']]
            steps.append(' · '.join([ref, *peers, group['nextCheck']]))
        for row in item['evidence']:
            if not row.get('challenge'):
                steps.append(row['source'] + ' · Нужны независимая проверка основания, контрпример, '
                             'оценка минимальности, приоритета и проверяемости результата.')
            if row.get('identityIncomplete'):
                steps.append(' · '.join([row['source'], *row.get('paths', []),
                             'Сверьте полный состав входов и гарантий по исходной карте. '
                             'Не переносите решение по одному совпадению строк.']))
        for n in sorted(indices):
            q = questions[n]
            steps.append(f"questions[{n}] · {q['id']} · {q['source']} · {q['nextCheck']}")
        if INCOMPLETE_MERGE in item['reviewReasons'] or (item['merge'] or {}).get('review'):
            steps.append('Восстановите все исходные ключи и независимо подтвердите состав объединения.')
        if 'Завершите сверку причин' in item['handoffBlockers']:
            steps.append('Разберите оставшиеся пары из --match-plan и проверьте ответы через --matches.')
        if 'Проверьте ссылки сценария и связанных проверок' in item['handoffBlockers']:
            keys = {r.get('key') for r in item['evidence']}
            steps.extend(q['nextCheck'] for q in questions if keys.intersection(q.get('evidenceKeys', [])))
        if not steps or 'Сверьте повторы одного эффекта и согласуйте общую правку и приёмку' in item['handoffBlockers']:
            steps.append('Сопоставьте источники, условия и критерии приёмки всех проявлений. '
                         'Подтвердите общую правку или различия независимой проверкой.')
        item['nextChecks'] = list(dict.fromkeys(steps))


def build(report, project, previous=None, *, match_plan=False, matches=None):
    """Pure projection. Only the current project supplies decisions and links."""
    validate_project(project)
    require(isinstance(report, dict), 'Expected audit export')
    project_id = project['id']
    require(report.get('format', 'praxislint-report-1') == 'praxislint-report-1',
            'Expected audit or program report')
    require(report.get('projectId') in (None, project_id), 'Wrong project')
    from revise import validate_projection
    validate_projection(report)
    claims = review_queue.checked_index(report)
    old = previous_items(previous, project_id)
    ambiguous = continuity.ambiguities(report)
    if previous:
        history = previous.get('history', {})
        require(isinstance(history, dict), 'Invalid backlog history')
        ambiguous.update(strings(history.get('ambiguousEntries', [])))
        # Older boards may still show distinct local inputs in different
        # cards or questions, even though the original passes are unavailable.
        prior = [r for item in old.values() for r in array(item.get('evidence'))]
        prior.extend(array(previous.get('questions', [])))
        ambiguous.update(continuity.collisions(e for r in prior for e in continuity.entries(r)))
    current, questions = candidates(report, project, ambiguous)
    if 'clarificationCoverage' in report:
        from recheck import for_backlog
        questions.extend(for_backlog(report['clarificationCoverage']))
    if 'invariantCoverage' in report:
        from recheck import promise_questions
        questions.extend(promise_questions(report['invariantCoverage']))
    scenario=report.get('scenarioCoverage',{})
    require(isinstance(scenario,dict),'Invalid scenario coverage')
    operations={}
    for flow in array(scenario.get('flows',[])):
        require(isinstance(flow,dict),'Expected a business operation')
        operations[text(flow.get('id'))]=flow
    questions.extend(flow_sources.declaration_questions(report))
    questions.extend(flow_sources.questions(report, operations))
    for result in array(scenario.get('results',[])):
        require(isinstance(result,dict),'Expected a scenario result')
        missing=strings(result.get('unlinked',[]))
        if 'nextCheck' not in result and not missing:
            continue
        flow_id=text(result.get('flow'))
        require(flow_id in operations,'Invalid open scenario')
        flow=operations[flow_id]
        paths=strings(result.get('paths',flow.get('paths')))
        require(paths and set(paths)<=set(strings(flow.get('paths'))),'Invalid scenario paths')
        if missing:
            require(set(missing)<=set(paths) and result.get('open') is True
                    and result.get('refs') and 'nextCheck' not in result,
                    'Invalid missing scenario links')
            paths=missing
            action='Сверить в коде недостающие входы и связать проверки со сценарием. '+text(result.get('question'))
        else:
            require(result.get('status')=='UNKNOWN' and not result.get('refs'),'Invalid open scenario')
            action=text(result['nextCheck'])
        label='scenario/'+text(result.get('case'))
        questions.append(dict(id=label,key=flow_id+'/'+label,flow=flow_id,scope='operation',
                              category='question',target=text(flow.get('name')),status='UNKNOWN',
                              paths=paths,source=text(result.get('source')),nextCheck=action))
    match_info=None
    if match_plan or matches is not None:
        require(not (match_plan and matches is not None),'Select one match phase')
        prepared=continuity.packet(report,project,previous,current,questions,subjects,key)
        if match_plan:
            return prepared[0]
        questions=deepcopy(questions)
        current,match_info=continuity.resolve(prepared,matches,current,questions,project,subjects)
    elif previous:
        require('matches' not in previous and 'matchDigest' not in previous,
                'Use --match-plan and --matches to continue a matched backlog')
    decisions = unique(project.get('decisions', []))
    groups = unique(project.get('merges', []), 'into')
    binding_context=[project_id,text(report.get('revision')),text(report.get('digest'))]
    due={k for k,d in decisions.items() if review_reasons(d,project)}
    due.update(k for k,rows in current.items() if any(r.get('identityIncomplete') for r in rows))
    retired = continuity.retired_decisions(previous,decisions) if previous else {}
    for name in decisions.keys() - current.keys():
        retired[name] = sorted({*retired.get(name, []), fingerprint(decisions[name])})
    if match_info:
        match_info['retiredDecisions']=retired
        if match_info['unsettled']:
            due.update(current)
    reconsider={v['key'] for v in (match_info or {}).get('decisions',[]) if v['decision']=='same'}
    aligned = reconsider if match_info and not match_info['unsettled'] else set()
    confirmed=[g for g in groups.values() if 'confirmation' in g]
    if confirmed:
        # Validate against the original evidence. An owner decision on a
        # merged item cannot be evaluated against a single unmerged member.
        original={k:[dict(row,backlogKey=k) for row in rows] for k,rows in current.items()}
        preview=review_queue.reviews(original,questions,subjects,binding_context,content_id,due,claims)
        review_queue.verify_merges(confirmed,preview)
    aliases = {name: target for target, group in groups.items() for name in group['from']}
    links = {}
    for link in project.get('links', []):
        links.setdefault(link['key'], []).append(link['ref'])

    # Apply only fully matched merges. An omitted path must not transfer an owner
    # decision to the remaining reports under a different scope.
    unresolved = sorted((set(groups) | set(aliases) | set(links) | set(decisions)) - current.keys())
    active = {name: group for name, group in groups.items()
              if name in current and all(k in current for k in group['from'])}
    items = []
    for name in sorted(current):
        target = aliases.get(name, name)
        if name != target and target in active:
            continue
        group = active.get(name)
        members = [name, *sorted(group['from'])] if group else [name]
        evidence = [dict(row, backlogKey=k) for k in members for row in current[k]]
        priority = min((e['priority'] for e in evidence if 'priority' in e), default=None)
        decision = decisions.get(name)
        reasons = review_reasons(decision, project)
        if group and group.get('review'):
            reasons.append(group['review'])
        if target in groups and target not in active:
            reasons.append(INCOMPLETE_MERGE)
        content = content_id(evidence)
        before = old.get(name)
        if before and before.get('ownerScope') and any('guarantee' in r for r in evidence):
            # Old scopes included local check numbers. Only migrate from a
            # complete prior observation whose original scope still verifies.
            prior = array(before.get('evidence'))
            if before['ownerScope'] == continuity.owner_scope(project_id, previous['digest'], prior, numbered=True):
                before = dict(before, ownerScope=continuity.owner_scope(project_id, previous['digest'], prior))
        scope, decision_content, binding, reason = bind_owner(
            previous, before, evidence, content, (project_id, report['digest']), decision,
            retired.get(name, []), bool(aligned.intersection(members)))
        if reason:
            reasons.append(reason)
        lane = decision['status'] if decision else 'proposed'
        if reasons:
            lane = 'review'
        item = dict(key=name, title=evidence[0]['title'] if name.startswith('I-') else evidence[0]['cause'],
                    priority=priority, content=content, evidence=evidence, merge=group,
                    links=[ref for member in members for ref in links.get(member, [])],
                    ownerScope=scope, decision=decision, decisionContent=decision_content,
                    lastDecision=binding, lane=lane, reviewReasons=reasons)
        if not before:
            item['change'] = 'new' if previous else 'baseline'
            if match_info and name in prepared[1]:
                item['change']='changed'
        else:
            compared = ('content', 'decision', 'links', 'lane', 'reviewReasons')
            change = (bool(reconsider.intersection(members))
                      or (previous['digest'] == report['digest'] and before.get('ownerScope', scope) != scope)
                      or review_queue.decision(group) != review_queue.decision(before.get('merge'))
                      or any(item[k] != before.get(k) for k in compared))
            item['change'] = 'changed' if change else 'unchanged'
        items.append(item)
    items.sort(key=lambda i: (list(LANES).index(i['lane']), i['priority'] or '—', i['key']))
    root_groups = handoff(items, questions)
    flow_sources.hold_unverified(items, scenario)
    if match_info and match_info['unsettled']:
        for item in items:
            item['readyForHandoff']=False
            item['handoffBlockers'].append('Завершите сверку причин')
    unavailable=due | {i['key'] for i in items if INCOMPLETE_MERGE in i['reviewReasons']}
    reviews=review_queue.attach(items,questions,subjects,binding_context,content_id,unavailable,claims)
    for item in items:
        before = old.get(item['key'])
        if item['change'] == 'unchanged' and 'handoffBlockers' in before:
            if (item['handoffBlockers'] != before['handoffBlockers'] or
                    ('reviewRefs' in before and item['reviewRefs'] != before['reviewRefs'])):
                item['change'] = 'changed'
    revision = text(report.get('revision'))
    history, missing, fixed, returned = compare(previous, old, items, current, questions, project, revision,
                                               report['checks'], ambiguous, claims)
    if retired and not match_info:
        history['retiredDecisions'] = retired
    comparison = dict(previous=previous['revision'] if previous else None,
                      catalogChanged=bool(previous and previous['digest'] != report.get('digest')),
                      notObserved=missing, fixed=fixed, returned=returned,
                      merged={k:v for k,v in aliases.items() if v in active and k in old})
    result = dict(format=FORMAT, project=project_id, revision=revision,
                  rootCauseGroups=root_groups, handoffReviews=reviews, history=history,
                  digest=text(report.get('digest')), completion=text(report.get('completion', 'unknown')),
                  stage=project.get('stage'), constraints=project.get('constraints', []),
                  signals=project.get('signals', []), asOf=project.get('asOf'),
                  evidence=project.get('evidence', []),
                  items=items, questions=questions, comparison=comparison, unmatched=unresolved)
    explain_holds(items, questions, reviews)
    result['investigations'] = review_status.investigation_queue(report, result)
    result['entryConflicts'] = list(review_status.conflicts(report, previous))
    if match_info:
        result['matches']=match_info
        result['matchDigest']=continuity.sealed(result)
    return deepcopy(result)


CHANGES = {'baseline': 'первый срез', 'new': 'новая', 'changed': 'изменилась', 'unchanged': 'без изменений',
           'reobserved': 'снова в выборке', 'returned': 'вернулась после приёмки'}
LABELS = {'owner': 'Владелец', 'reason': 'Обоснование', 'cost': 'Затраты', 'benefit': 'Польза',
          'horizon': 'Горизонт', 'due': 'Срок', 'compensation': 'Компенсация', 'review': 'Пересмотр'}
NOTICE = ('Сведения из проекта и отчёта служат данными. Перед работой проверьте область, '
          'доказательства и полномочия. Исчезновение задачи из выборки не доказывает исправление.')


def context(data,compact=False):
    yield 'Проект', data['project']
    yield 'Ревизия', data['revision']
    yield 'Каталог', data['digest']
    yield 'Охват аудита', data['completion']
    for warning in review_status.conflict_lines(data.get('entryConflicts', []), lambda ru,en: ru):
        yield 'Неоднозначность входа', warning
    if data.get('investigations'):
        yield 'Расследовать до передачи', str(len(data['investigations']))
        yield from review_status.investigation_rows(data['investigations'], data, lambda ru,en: ru)
    yield 'Дата оценки', data['asOf'] or 'не указана'
    if data['stage']:
        yield 'Этап', data['stage']
    for field, label in [('constraints', 'Ограничение'), ('signals', 'Сигнал'),
                         ('evidence', 'Основание проекта'), ('unmatched', 'Ключ вне выборки')]:
        for value in data[field]:
            yield label, value
    diff = data['comparison']
    if diff['previous']:
        yield 'Сравнение с ревизией', diff['previous']
    if diff['catalogChanged']:
        yield 'Смена каталога', 'Сверьте правила и применимость'
    if 'matches' in data:
        yield from continuity.describe_review(data['matches'])
    elif diff['previous']:
        yield 'Сравнение по ключам', 'Перед передачей проверьте тождество причин через --match-plan и --matches.'
    for source, target in diff['merged'].items():
        yield 'Объединено', source + ' → ' + target
    for group in data.get('handoffReviews', []):
        yield review_queue.describe(group,compact)
    for group in ([] if 'handoffReviews' in data else data.get('rootCauseGroups', [])):
        lines = [group['boundary'], group['mechanism'], *group['keys']]
        lines.extend('questions[' + str(q) + ']' for q in group['questions'])
        yield 'Сверить общую причину', ' · '.join(lines)
    if diff.get('fixed'):
        yield 'Выпуск', 'Готовность к выпуску проверьте отдельно.'
    for kind, title, value, checks in recheck_groups(data, lambda ru, en: ru):
        yield title, value
        if not compact or kind != 'notObserved':
            yield from checks


def recheck_groups(data, tr):
    """Report the original observation even if the immediately preceding snapshot was a gap."""
    diff = data['comparison']
    if not (diff.get('fixed') or diff['notObserved'] or diff.get('returned')):
        return
    entries = {}
    for entry in data.get('history', {}).get('absent', []):
        name = entry.get('key')
        if not isinstance(name, str):
            continue
        entries[name] = entry if name not in entries else None
    for event in diff.get('returned', []):
        value = ' · '.join([event['key'], event['fixedAt'] + ' → ' + event['revision']])
        yield 'returned', tr('Вернулась после приёмки', 'Returned after acceptance'), value, []
    for row in diff['notObserved']:
        entry = entries.get(row['key']) or {}
        value = ' · '.join(filter(None, [row['key'], entry.get('revision'), row['title']]))
        checks = [(tr('Сверить критерий', 'Check criterion'), name + ' · ' + criterion)
                  for name, criterion in entry.get('criteria', [])]
        yield 'notObserved', tr('Нет в новом срезе, приёмка не подтверждена',
                                'Absent from this snapshot, acceptance unconfirmed'), value, checks
    for proof in diff.get('fixed', []):
        entry = entries.get(proof['key'])
        value = proof['key'] + ' · ' + proof['revision']
        if (entry and isinstance(proof.get('content'), str) and proof['content'].strip()
                and entry.get('content') == proof['content']):
            if isinstance(entry.get('title'), str) and entry['title'].strip():
                value += ' · ' + entry['title']
            if isinstance(entry.get('revision'), str) and entry['revision'].strip():
                value += ' · ' + tr('Исходная ревизия ', 'Original revision ') + entry['revision']
        checks = [(tr('Приёмка пройдена', 'Acceptance passed'),
                   ' · '.join([check.get('backlogKey', proof['key']), check['acceptance'],
                               check['observed'], check['source']])) for check in proof['checks']]
        yield 'fixed', tr('Устранено', 'Verified fix'), value, checks


def observation(row):
    if row['category'] == 'initiative':
        yield 'Инициатива', row['title']
    else:
        yield 'Проверка', ' · '.join([row['id'], row['status'], row['category'],
                                      row['scope'], row['target'], *row['paths']])
    if row.get('guarantee'):
        from guarantees import describe
        yield 'Гарантия', describe(row['guarantee'])
    yield 'Свидетельство', row['source']
    if 'obligation' in row:
        yield 'Обязательство', row['obligation']['promise']
        yield 'Источник обязательства', row['obligation']['source']
    if 'basis' in row:
        yield 'Контракт проекта', row['basis']['promise'] + ' · ' + row['basis']['at']
    if 'amendment' in row:
        from revise import history
        yield from history(row)
    if root_cause(row):
        yield 'Граница и механизм', ' · '.join(root_cause(row))
    if row.get('verification') and row.get('amendment',{}).get('stage') not in ('question','review'):
        yield 'Сверка', row['decision'] + ' · ' + row['verification']
    if row.get('counterexample'):
        yield 'Контрпример', text(row['counterexample'])


def readiness(item):
    if item.get('readyForHandoff'):
        if item['lane'] == 'accepted':
            return 'Принято владельцем · проверка передачи пройдена'
        if item['lane'] != 'proposed':
            return 'Проверка качества пройдена · действует решение или требуется пересмотр'
        return 'Готова к передаче на согласование'
    return 'Не готова к передаче · ' + ' · '.join(item.get('handoffBlockers', ['нет оценки качества']))


def review_details(item):
    for step in item.get('nextChecks', []):
        yield 'Что проверить', step
    if item.get('reviewRefs'):
        yield 'Сверить связи', ' · '.join(item['reviewRefs'])
    proof=(item.get('merge') or {}).get('confirmation')
    if proof:
        yield 'Сверка объединения', proof['reviewer']+' · '+proof['source']
        yield 'Контрпример объединения', proof['counterexample']


def details(item):
    yield 'Качество задачи', readiness(item)
    yield from review_details(item)
    decision = item['decision']
    if decision:
        label = 'Решение требует пересмотра' if item['lane'] == 'review' else 'Решение'
        yield label, STATES[decision['status']]
        for field, label in LABELS.items():
            if field in decision:
                yield label, decision[field]
        for trigger in decision['triggers']:
            yield 'Условие возврата', trigger
    else:
        yield 'Решение', 'Согласование владельца не зафиксировано'
    for reason in item['reviewReasons']:
        yield 'Проверить решение', reason
    if item['merge']:
        yield 'Основание объединения', item['merge']['reason']
    for ref in item['links']:
        yield 'Связь', ref
    for n,row in enumerate(item['evidence']):
        if len(item['evidence']) > 1 or item.get('reviewRefs'):
            yield 'Исходный ключ', f"evidence[{n}] · "+row['backlogKey']
        yield from observation(row)
        yield 'Причина', row['cause']
        yield 'Последствие', row['consequence']
        yield 'Предложение', row['fix']
        yield 'Приёмка', row['acceptance']


def sections(data):
    for lane, title in LANES.items():
        items = [item for item in data['items'] if item['lane'] == lane]
        if items:
            cards = []
            for item in items:
                heading = ' · '.join(filter(None, [item['priority'], item['key'], CHANGES[item['change']]]))
                cards.append((heading, item['title'], details(item)))
            yield title, cards
    if data['questions']:
        yield 'Требуют проверки', [(row['status'], f"questions[{n}] · "+row['nextCheck'], observation(row))
                                   for n,row in enumerate(data['questions'])]


def literal(value):
    """One Markdown code span even for multiline input containing backticks."""
    fence = '`' * (1 + max(map(len, re.findall(r'`+', value)), default=0))
    escaped = value.replace('\\', '\\\\').replace('\r', r'\r').replace('\n', r'\n').replace('\t', r'\t')
    return fence + ' ' + escaped + ' ' + fence


def advice(plan):
    if plan is not None:
        from roadmap import rows
        yield from rows(plan)


def brief(data,*,plan=None):
    """Stable item index for a small context. Keep the full evidence in JSON."""
    prefix='backlog.' if plan else ''
    lines=['# PraxisLint · краткая передача', '', NOTICE, '',
           f'Используйте {prefix}items из сопутствующего JSON по точному key. Перед переносом сверьте '
           'evidence, решение владельца, связи, приёмку и совпадения в трекере. '
           'Вопросы не включайте в задачи исправления.', '']
    lines.extend(f'- **{k}** · {literal(v)}' for k,v in advice(plan))
    lines.extend(f'- **{k}** · {literal(v)}' for k,v in context(data,compact=True))
    lines.append(f"- Ключей бэклога · {len(data['items'])}")
    for lane,title in LANES.items():
        cards=[i for i in data['items'] if i['lane']==lane]
        if cards:
            lines.extend(['', f'## {title} · {len(cards)}', ''])
        for item in cards:
            label=' · '.join(filter(None,[item['priority'],item['key'],CHANGES[item['change']]]))
            lines.append(f"- {label} · {literal(item['title'])}")
            lines.append(f"  - {literal(readiness(item))}")
            if lane == 'review' and item['decision']:
                lines.append("  - Решение требует пересмотра · " + STATES[item['decision']['status']])
            for field,value in review_details(item):
                lines.append(f"  - {field} · {literal(value)}")
            for reason in item['reviewReasons']:
                lines.append(f"  - {literal(reason)}")
    counts=Counter(r['id'] for r in data['questions'])
    if counts:
        lines.extend(['', f"## Вопросы по правилам · {len(data['questions'])}", '',
                      f'Смотрите {prefix}questions в JSON по полю id. Один ID может относиться к разным объектам.', ''])
        lines.extend(f'- {literal(k)} · {n}' for k,n in counts.most_common())
    return '\n'.join(lines)+'\n'


def markdown(data,*,plan=None):
    lines = ['# Бэклог PraxisLint', '', NOTICE, '']
    lines.extend(f'- **{k}** · {literal(v)}' for k,v in advice(plan))
    lines.extend(f'- **{k}** · {literal(v)}' for k, v in context(data))
    lines.append(f"- Ключей бэклога · {len(data['items'])}. Вопросов · {len(data['questions'])}.")
    for title, cards in sections(data):
        lines.extend(['', f'## {title} · {len(cards)}'])
        for heading, name, rows in cards:
            lines.extend(['', '### ' + heading, '', literal(name), ''])
            lines.extend(f'- **{k}** · {literal(v)}' for k, v in rows)
    return '\n'.join(lines) + '\n'


def html(data,*,plan=None):
    from audit_view import HEAD, mast

    def listing(rows):
        return ''.join(f'<div class="rule"><b>{label}</b><span>{escape(value)}</span></div>'
                       for label, value in rows)

    groups = list(sections(data))
    counts=Counter(i['lane'] for i in data['items'])
    changes=Counter(i['change'] for i in data['items'])
    metrics=[(len(data['items']),'Ключи бэклога'),
             (sum(i['readyForHandoff'] and i['lane']=='accepted' for i in data['items']),'Принято и допущено'),
             (sum(not i['readyForHandoff'] for i in data['items']),'Карточки с блокировками'),
             (counts['review'],'На пересмотр'),
             (counts['deferred'],'Отложено'),(len(data['questions']),'Открытые вопросы')]
    page = [HEAD.replace('Углублённый аудит', 'Дорожная карта'),
            mast('TL;DR'), '<h1>Дорожная карта · ' + escape(data['project']) + '</h1>',
            '<p>Охват · '+escape(data['completion'])+'</p>']
    if plan is not None:
        import roadmap
        page.append(listing(roadmap.opening(plan)))
    page.append('<div class="metrics">' + ''.join(f'<div><b>{n}</b>{label}</div>' for n,label in metrics)+'</div>')
    if data['comparison']['previous']:
        page.append(f'<p>Новых · {changes["new"]} · Изменилось · {changes["changed"]} · '
                    f'Без изменений · {changes["unchanged"]} · Снова в выборке · {changes["reobserved"]} · '
                    f'Устранено · {len(data["comparison"].get("fixed", []))} · '
                    f'Вернулось · {changes["returned"]} · Вне выборки · '
                    f'{len(data["comparison"]["notObserved"])}</p>')
    page.append('<nav>')
    if data.get('investigations'):
        page.append('<a href="#investigations">Расследовать</a>')
    for n, (title, cards) in enumerate(groups):
        page.append(f'<a href="#s{n}">{title} · {len(cards)}</a>')
    page += ['</nav></header>', f'<p class="notice">{NOTICE}</p>']
    if plan is not None:
        rest = listing(roadmap.following(plan))
        if rest:
            page.append('<article><h2>Дальнейшие шаги и решения владельца</h2>'+rest+'</article>')
    page.append(review_status.investigation_html(data.get('investigations'), data, lambda ru,en: ru))
    page.append('<article>' + listing(context(dict(data, investigations=[]))) + '</article>')
    anchors = {item['key']: n for n,item in enumerate(data['items'])}
    for n, (title, cards) in enumerate(groups):
        page.append(f'<h2 id="s{n}">{title} · {len(cards)}</h2>')
        if cards[0][0] in ('UNKNOWN','PARTIAL'):
            by_rule=defaultdict(list)
            for n,row in enumerate(data['questions']):
                by_rule[row['id']].append((n,row))
            for rule,group in sorted(by_rule.items(),key=lambda pair:-len(pair[1])):
                page.append(f'<details class="block"><summary>{escape(rule)} · {len(group)}</summary>')
                for pos,row in group:
                    page.append(f'<details class="row"><summary>questions[{pos}] · {escape(row["status"])} · '
                                f'{escape(row["target"])}</summary><p>{escape(row["nextCheck"])}</p>'
                                f'{listing(observation(row))}</details>')
                page.append('</details>')
        else:
            members = [item for item in data['items'] if LANES[item['lane']] == title]
            for item, (heading, name, rows) in zip(members, cards):
                page.append(f'<article class="action" id="card-{anchors[item["key"]]}"><span class="tag">{escape(heading)}</span>'
                            f'<h3>{escape(name)}</h3>{listing(rows)}</article>')
        page.append('<a href="#top">К сводке ↑</a>')
    page.append('</body></html>')
    return ''.join(page)
