"""Trace handoff holds to precise evidence without making semantic decisions."""
from collections import defaultdict
import re

import flow_sources

from assessment import array, fields, require, text
from discovery import fingerprint


def validate(group):
    if 'confirmation' not in group:
        return
    proof=group['confirmation']
    fields(proof,'token reviewer independent source counterexample')
    require('review' not in group and proof['independent'] is True,
            'A reviewed merge needs an independent decision with no open review')
    for k in ('token','reviewer','source','counterexample'):
        text(proof[k])


def question_id(row):
    # Location and execution IDs can change between audits.
    fields=('id','scope','target','status','nextCheck','rootCause','revisionNeeds','decision','aspect')
    if 'obligation' in row:
        fields += ('obligation',)
    if 'pendingObligations' in row:
        fields += ('pendingObligations',)
    guarantee=row.get('guarantee',{})
    question = {k:row.get(k) for k in fields}
    amendment = row.get('amendment',{})
    if 'originalAction' in amendment:
        edit = amendment['edit']
        proposal = {k:edit[k] for k in ('fix','acceptance') if k in edit}
        if proposal:
            question['proposal'] = proposal
    return fingerprint([question,row.get('basis',{}).get('promise'),
                        [guarantee.get(k) for k in ('operation','stage','condition','promise')]
                        if isinstance(guarantee,dict) else None])


def _citations(source, binding, historical):
    text(source)
    if not historical or historical == 5:
        # Parse a whole observation so a comma does not end the explanation.
        for address in flow_sources.addresses(source, {}, review=True, binding=binding, previous=historical == 5):
            if address is not None:
                yield address
        return
    # Retain the earlier parser solely to detect lost historical coordinates.
    separator = r'[,;·\n][ \t]*' if historical < 4 else r'[,;·\n]\s*'
    for part in re.split(separator, source):
        if part[:1].isspace():
            continue
        if historical < 4 and re.search(r':[0-9]+\s+[-–—]\s*[0-9]', part):
            continue
        for address in flow_sources.addresses(part, {}, binding=binding):
            if address is None:
                break
            yield address


def cited_addresses(source, *, binding=False, historical=False):
    """Compare sets of lines without expanding large ranges."""
    merged = []
    for name, first, last in sorted(_citations(source, binding, historical)):
        if merged and merged[-1][0] == name and first <= merged[-1][2] + 1:
            _, start, end = merged[-1]
            merged[-1] = name, start, max(last, end)
        else:
            merged.append((name, first, last))
    return tuple(merged)


WORK_VERSION = 6


def action_target(row):
    """The assigned paths identify a mapped subject within this snapshot."""
    return ', '.join(sorted(row['paths'])) if row['paths'] else text(row['target'])


def same_work(row, *, legacy=False, version=WORK_VERSION):
    """A second rule does not create a second implementation task."""
    # Compare the implementation independently of its grounds and tests.
    fields = ('scope', 'target', 'fix')
    if legacy:
        fields = ('scope', 'target', 'cause', 'consequence', 'fix', 'acceptance')
    entries = row.get('profile', {}).get('entries', [])
    components = sorted(fingerprint([e.get('key'), e.get('component')]) for e in entries)
    location = cited_addresses(row['source']) or row['source']
    target = text(row['target']) if legacy or version == 2 else action_target(row)
    values = [target if k == 'target' else text(row[k]) for k in fields]
    return ('work', target, fingerprint([values, sorted(row['paths']), components, location]))


def overlap(left, right):
    """Compare normalized source intervals without enumerating line numbers."""
    a, b = cited_addresses(left), cited_addresses(right)
    i = j = 0
    while i < len(a) and j < len(b):
        name, start, end = a[i]
        other, first, last = b[j]
        if (name, end) < (other, first):
            i += 1
        elif (other, last) < (name, start):
            j += 1
        else:
            return True
    return False


def input_parts(row):
    """One local coordinate per mapped input. Never use a subset for consent."""
    components = {e.get('key'): e.get('component')
                  for e in row.get('profile', {}).get('entries', [])}
    for path in row.get('paths', []):
        yield row['scope'], path, components.get(path)


def partial_objections(rows, objections):
    """Match a wider or narrower suspended action against its own original binding."""
    by_path = defaultdict(list)
    wider = defaultdict(list)
    for index, (q, links) in enumerate(objections):
        for scope, path, component in input_parts(q):
            record = index, q, component, links
            by_path[scope, path].append(record)
            if len(q['paths']) > 1:
                wider[scope, path].append(record)
    for row in rows:
        candidates = by_path if len(row['paths']) > 1 else wider
        if not candidates:
            continue
        seen = set()
        for scope, path, component in input_parts(row):
            for index, q, other, links in candidates.get((scope, path), ()):
                if index in seen or (component and other and component != other):
                    continue
                seen.add(index)
                if set(q['paths']) == set(row['paths']):
                    continue
                for link in links:
                    if len(link) == 4:  # Ambiguous historical projection.
                        yield row, q, link
                    elif link[-2] == 'effect':
                        if fingerprint(effect_identity(q, row)) == link[-1]:
                            yield row, q, link
                    elif (row['source'] == q['source'] or overlap(row['source'], q['source'])):
                        if same_work(dict(q, fix=row['fix']))[2] == link[-1]:
                            yield row, q, link


def work_groups(rows, questions=()):
    """Index connected citations for review only. Keep exact evidence for consent."""
    parent = {}
    seen = set()
    spans = defaultdict(list)
    hidden = defaultdict(list)
    for q in questions:
        if q.get('withheldWork'):
            hidden[legacy_subject(q)].append(q)

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def join(left, right):
        left, right = find(left), find(right)
        parent[max(left,right)] = min(left,right)

    rows = list(rows)
    multiple = any(len(r['paths']) > 1 for r in rows)
    for row in rows:
        key = same_work(row)[2]
        if key in seen:
            continue
        seen.add(key)
        parent.setdefault(key,key)
        # Compare remedies within the same object and implementation only.
        family = same_work(dict(row,source='*'))[2]
        sites = cited_addresses(row['source'])
        for name, start, end in sites:
            spans[family,name].append((start,end,key))
        if multiple:
            for part in input_parts(row):
                for name, start, end in sites or [(None, 1, 1)]:
                    source = name if sites else (None, row['source'])
                    spans[part, text(row['fix']), source].append((start,end,key))
        # A suspended proposal has no cleartext fix. Test the live proposal
        # against the original digest using the suspended evidence addresses.
        for q in hidden.get(legacy_subject(row), ()):
            digest = q['withheldWork']
            if overlap(row['source'], q['source']) and same_work(dict(row,source=q['source']))[2] == digest:
                parent.setdefault(digest,digest)
                join(key,digest)
    for intervals in spans.values():
        limit = 0
        for start, end, key in sorted(intervals):
            if start > limit:
                leader, limit = key, end
            else:
                join(leader,key)
                limit = max(limit,end)
    return {key:find(key) for key in parent}


def effect_identity(row, claim=None, *, version=WORK_VERSION):
    """The effect can be disputed even when a different remedy is suggested."""
    claim = row if claim is None else claim
    target = row['target'] if version == 2 else action_target(row)
    return (row['scope'], target, tuple(sorted(row['paths'])),
            text(claim.get('cause')), text(claim.get('consequence')))


def checked_index(report):
    """Validate the export before preparing a match, a brief or a handoff."""
    for row in array(report.get('checks', [])):
        require(isinstance(row, dict), 'Expected audit check')
        if 'withheldWorkVersion' in row:
            version = row['withheldWorkVersion']
            require(type(version) is int and version in (2, 3, 4, 5, WORK_VERSION),
                    'Unsupported withheld work version. Re-export the original session')
        if any(k in row for k in ('withheldWork', 'withheldEffect', 'withheldWorkVersion')):
            require(row.get('category') == 'question' and row.get('status') in ('UNKNOWN', 'PARTIAL'),
                    'Suspended action must be an open question. Re-export the original session')
    if 'causeRefVersion' in report:
        from program import CAUSE_REF_VERSION
        version = report['causeRefVersion']
        require(type(version) is int and version == CAUSE_REF_VERSION,
                'Unsupported cause references. Re-export the original session')
    elif 'causeIndex' not in report and 'causeDigest' not in report:
        return None
    index = report.get('causeIndex')
    require(isinstance(index, dict) and report.get('causeDigest') == fingerprint(index),
            'Changed cause index. Export again')
    return index


def legacy_subject(row, *, version=WORK_VERSION):
    target = row['target'] if version == 2 else action_target(row)
    return ('legacy', row['scope'], target, tuple(sorted(row['paths'])))


def action_links(row, work):
    """Local links bind a handoff to questions within this report."""
    anchor = legacy_subject(row)
    return (anchor, (*anchor, 'work', work[2]),
            (*anchor, 'effect', fingerprint(effect_identity(row))))


def effect_disputed(row):
    # A sibling withheld by this objection is not a new independent objection.
    review = row.get('independentReview', {})
    require(isinstance(review, dict), 'Expected historical review')
    return not row.get('heldBy') and review.get('decision') != 'confirmed'


def withheld(row, claims, *, historical=False):
    """Find lost or inconsistent projection links before offering a merge."""
    anchor = legacy_subject(row)
    key = row.get('key')
    if row.get('withheldWorkVersion') in (2,3,4,5):
        # A historical hash might exclude a valid citation before a time
        # interval in prose. It cannot safely disprove a shared remedy.
        if cited_addresses(row['source'], historical=row['withheldWorkVersion']) != cited_addresses(row['source']):
            yield anchor
            return
    if row.get('withheldWorkVersion') == 2 and not historical:
        # Version 2 bound a free-form name even on a mapped path.
        # An alias cannot be ruled out from a digest of a hidden fix.
        yield anchor
        return
    if 'withheldWorkVersion' not in row:
        # Old work hashes included acceptance, cause and effect. They cannot
        # rule out the same implementation. An opportunity may have status
        # PASS and no challenge, including when the conflicting check was N/A.
        marked = any(k in row for k in ('withheldWork', 'withheldEffect', 'reportedAction'))
        uncertain = claims is None and (row.get('reportedStatus') == 'PASS'
                                       or row.get('decision') in ('pending', 'disputed', 'unknown'))
        if (marked or uncertain or key in (claims or {}) or row.get('challenge')
                or row.get('heldBy') or row.get('reportedStatus') == 'FAIL'):
            yield anchor
        return

    work, effect = row.get('withheldWork'), row.get('withheldEffect')
    claim = row.get('reportedAction') if claims is None else claims.get(key)
    complete = all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) for v in (work, effect))
    if claims is not None or claim is not None:
        complete = (complete and isinstance(claim, dict) and 'cause' in claim and 'consequence' in claim
                    and effect == fingerprint(effect_identity(row, claim, version=row['withheldWorkVersion'])))
    if not complete:
        yield anchor
        return
    # A correct projection already suspends these siblings. A mixed report
    # must not release them on the strength of a version marker alone.
    yield (*anchor, 'work', work)
    if effect_disputed(row):
        yield (*anchor, 'effect', effect)


def reviews(items,questions,subjects,context,content_id,due,claims=None):
    """Index each subject once, even when many observations share it."""
    actions = [row for rows in items.values() for row in rows if row['category'] != 'initiative']
    families = work_groups(actions, questions)
    targets = defaultdict(set)
    for row in actions:
        targets[families[same_work(row)[2]]].update(row['paths'])
    pending=defaultdict(list)
    address_questions=defaultdict(list)
    objections = []
    for index,row in enumerate(questions):
        links = []
        for subject in withheld(row, claims):
            links.append(subject)
            if len(subject)==6 and subject[-2]=='work':
                subject = (*subject[:-1], families.get(subject[-1], subject[-1]))
            pending[subject].append(index)
        if links:
            objections.append((row, links))
        if row['id'].startswith('location/') and row.get('flow'):
            for ref in row.get('evidenceKeys',[]):
                address_questions[ref].append(index)
        for subject in subjects([row]):
            pending[subject].append(index)
    shared = defaultdict(set)
    for row, _, link in partial_objections(actions, objections):
        if len(link) == 6 and link[-2] == 'work':
            link = (*link[:-1], families.get(link[-1], link[-1]))
        shared[families[same_work(row)[2]]].add(link)
    members=defaultdict(lambda:defaultdict(list))
    blocked=set(due)
    for key,rows in items.items():
        for pos,row in enumerate(rows):
            related=subjects([row])
            if row['category'] != 'initiative':
                work = same_work(row)
                family = families[work[2]]
                work = ('work', ', '.join(sorted(targets[family])) or work[1], family)
                members[work][key].append(pos)
                related.update(action_links(row, work))
                related.update(shared[family])
            linked=address_questions.get(row.get('key'))
            if linked:
                # Bind only the cited check, never a sibling with a different
                # aspect. A shared root must still prevent group confirmation.
                location=('location', row['key'])
                related.add(location)
                for subject in related:
                    if subject[0] in ('root', 'location'):
                        pending[subject].extend(linked)
            for subject in related:
                if subject[0]=='root' or subject in pending:
                    members[subject][key].append(pos)
                if subject in pending:
                    blocked.add(key)
    groups=[]
    for subject,links in sorted(members.items()):
        indices=sorted(set(pending.get(subject,[])))
        if len(links)==1 and not indices:
            continue
        root=subject[0]=='root'
        work=subject[0]=='work'
        if work:
            # An existing shared cause already holds these exact participants.
            roots = [items[k][i].get('rootCause') for k in links for i in links[k]]
            if roots[0] and all(r == roots[0] for r in roots):
                continue
        names={'location':('key',),'root':('boundary','mechanism'), 'check':('scope','target','id'),
               'work':('target',), 'legacy':('scope','target'),
               'mapped':('scope','component','operation','label','source','id'),
               'entry':('operation','label','source','id')}
        criteria=dict(zip(names[subject[0]],subject[1:]))
        members_list=[dict(key=k,evidence=links[k]) for k in sorted(links)]
        participants=[(k,content_id([items[k][i] for i in links[k]])) for k in sorted(links)]
        # Exact addresses distinguish the work today. History tracks the
        # participants, including separate groups over the same pair of cards.
        stable = (subject[:2], members_list) if work else subject
        identity=[stable,participants,sorted(question_id(questions[i]) for i in indices)]
        ref='R-'+fingerprint(identity)[:24]
        if subject[0]=='legacy':
            action='Повторите экспорт из исходной сессии и сверьте приостановленную правку.'
        elif work:
            action='Сверьте одинаковые правки и приёмку по всем указанным правилам до передачи.'
        elif root:
            action='Сверьте условие, эффект и общую правку. Проверьте приёмку каждого проявления.'
        else:
            action='Уточните, относится ли вопрос к той же гарантии и условию. Сверьте основание по источнику.'
        if indices:
            action+=' Проверьте nextCheck каждого указанного вопроса до передачи.'
        group=dict(ref=ref,kind=subject[0],match=criteria,members=members_list,
                   questions=indices,nextCheck=action)
        if ((root or work) and len(links)>1 and not blocked.intersection(links)
                and all(len(items[k])==len(links[k]) and
                        all(row.get('challenge') and row['backlogKey']==k for row in items[k])
                        for k in links)):
            # Confirmation binds the exact original evidence, even if the
            # human-facing reference survived a change of line numbers.
            exact=[(k,sorted(fingerprint(row) for row in items[k])) for k in sorted(links)]
            binding = subject
            if work:
                # Keep an existing unambiguous confirmation valid. Newly
                # overlapping participants must all be reviewed together.
                prior = {same_work(row, legacy=True) for k in links for row in items[k]}
                if len(prior) == 1:
                    binding = prior.pop()
            group['mergeToken']=fingerprint(['merge-1',context,binding,exact])
        groups.append(group)
    return groups


def verify_merges(confirmed,preview):
    allowed={g['mergeToken']:{m['key'] for m in g['members']}
             for g in preview if 'mergeToken' in g}
    for group in confirmed:
        require(allowed.get(group['confirmation']['token'])=={group['into'],*group['from']},
                'Stale or incomplete merge confirmation. Rebuild without this merge and review all participants')


def attach(items,questions,subjects,context,content_id,due,claims=None):
    by_key={i['key']:i for i in items}
    groups=reviews({k:i['evidence'] for k,i in by_key.items()},questions,subjects,context,content_id,due,claims)
    for item in items:
        item['reviewRefs']=[]
    for group in groups:
        for m in group['members']:
            item=by_key[m['key']]
            item['reviewRefs'].append(group['ref'])
            if group['kind'] == 'work':
                item['readyForHandoff'] = False
                item['handoffBlockers'].append('Совпадает правка. Сверьте все условия приёмки · ' + group['ref'])
            if group['kind'] == 'legacy':
                item['readyForHandoff'] = False
                item['handoffBlockers'].append(group['nextCheck'])
            if item['merge'] or item['key'] in due:
                group.pop('mergeToken',None)
    return groups


def decision(group):
    """A renewed token alone is not a change of work."""
    if not group:
        return group
    require(isinstance(group,dict),'Invalid merge record')
    if 'confirmation' not in group:
        return group
    validate(group)
    return dict(group,confirmation={k:v for k,v in group['confirmation'].items() if k!='token'})


def describe(group,compact=False):
    members=[]
    for link in ([] if compact else group['members']):
        indices=', '.join(map(str,link['evidence']))
        members.append(link['key']+' evidence['+indices+']')
    members.extend('questions['+str(n)+']' for n in group['questions'])
    title={'location':'Ссылка проверки','root':'Общая причина','check':'Общая проверка',
           'mapped':'Проверка одного входа','entry':'Общий вход','work':'Повтор правки','legacy':'Прежний экспорт'}[group['kind']]
    values=[group['ref'],*group['match'].values(),*members]
    if not compact:
        values.append(group['nextCheck'])
    return title,' · '.join(values)
