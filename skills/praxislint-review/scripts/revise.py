"""Replay contract and action amendments against an immutable audit and its original verdicts."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unicodedata import category, name as unicode_name, normalize

import audit
import depth
from assessment import array, fields, require, text
from discovery import fingerprint

FORMAT = 'praxislint-revision-1'


def indexed(replies):
    result = {}
    for reply in array(replies):
        require(isinstance(reply, dict), 'Expected an amendment response')
        key = text(reply.get('key'))
        require(key == reply['key'] and key not in result, 'Invalid or duplicate amendment key')
        result[key] = reply
    return result


def comparable(value):
    """Ignore formatting-only differences without rewriting the submitted text."""
    def keep(c):
        if c.isspace():
            return True
        if category(c).startswith('C'):
            return False
        # Filler letters and variation selectors can survive control filtering.
        name = unicode_name(c,'')
        return (not name.endswith('FILLER') and 'VARIATION SELECTOR' not in name
                and name not in ('COMBINING GRAPHEME JOINER','BRAILLE PATTERN BLANK'))
    visible = ''.join(c for c in value if keep(c))
    return ' '.join(normalize('NFC',visible).split())


def identity(name):
    require(text(name) == name, 'Use a canonical participant ID')
    key = comparable(normalize('NFKC',name).casefold())
    require(any(c.isalnum() or category(c)[0] in 'PS' for c in key), 'Empty participant ID')
    return key


def check_review(job, response, editor, original):
    """Use the same five tests and counterexample policy as the first verification."""
    fields(response, 'key token reviewer independent decision source', 'quality counterexample rootCause')
    require(response['token'] == job['token'], 'Stale review')
    require(response['independent'] is True and identity(response['reviewer']) != identity(editor),
            'A separate reviewer must attest independence')
    verdict = {k:v for k,v in response.items() if k not in ('token','reviewer','independent')}
    claim = job['claim']
    verify = dict(role='verify',number=1,claims=[claim],token=job['token'])
    audit.accept(dict(jobs=[verify],history=[]),dict(token=job['token'],verdicts=[verdict]))
    if 'rootCause' in original:
        require(verdict.get('rootCause',original['rootCause']) == original['rootCause'],
                'Reconcile a different root cause separately')
        verdict['rootCause'] = original['rootCause']
    return verdict


ACTION_FIELDS = {'minimal':'fix', 'testable':'acceptance'}
ACTION_LABELS = {'fix':'Изменение', 'acceptance':'Приёмка'}


def amended(claim, edit, replace, bounds):
    """Only the explicitly disputed fields may change. Apply paired changes together."""
    if replace:
        fields(edit,'key token editor '+' '.join(replace))
        for name in replace:
            value = text(edit[name])
            proposal = comparable(value)
            require(any(c.isalnum() for c in proposal), 'Describe the proposed change in words')
            require(value == edit[name] and proposal != comparable(claim[name]),
                    'Expected a changed '+name)
        return dict(claim, **{name:edit[name] for name in replace})
    fields(edit,'key token editor basis')
    basis = edit['basis']
    fields(basis,'promise at')
    require(text(basis['promise'])==basis['promise'], 'Expected a specific promise')
    depth.location(basis['at'],bounds)
    require(basis['at']!=claim['basis']['at'] or basis['promise']!=text(claim['basis']['promise']),
            'Unchanged contract')
    return dict(claim,basis=basis)


def coverage_review(session, context, checks, original, candidate, edit, response, profile, jobs):
    """A fresh challenge verifies a finding. A separate judgment verifies substitution."""
    import program
    fields(edit, 'key token editor replacement')
    editor = identity(edit['editor'])
    key, replacement = edit['key'], text(edit['replacement'])
    require(edit['token'] == context['session'] and session['status'] == 'stopped'
            and not program.unresolved(session), 'Use the latest completed session seal and finish unavailable work')
    require(replacement == edit['replacement'] and replacement in checks, 'Unknown replacement')
    old, new = checks[key], checks[replacement]
    focus, inputs = program.late_focus(session, old, replacement)
    prior = old.get('independentReview', {})
    require(not prior or prior['decision'] == 'confirmed', 'An earlier objection remains open')
    require(new.get('challenge') and new.get('decision') == 'confirmed' and new.get('quality', {}).get('rule') is True
            and new.get('heldBy') and not new.get('relatedChecks') and 'guarantee' not in new
            and new.get('obligation') == focus['obligation'], 'Expected a newly verified bound failure')
    # Exact literals, full paths and evidence, including the effect and acceptance.
    # Only the local requirement and its resulting level and challenge may differ.
    def subject(row):
        return {k:v for k,v in row.items() if k not in
                ('key','level','ceiling','challenge','catalogDecision','obligation')}
    require(subject(original) == subject(candidate)
            and ('rootCause' not in prior or prior['rootCause'] == new.get('rootCause')),
            'Different scope, evidence, action or effect. Keep the original hold')
    require(all(r['key'] == replacement for r in checks.values() if r.get('heldBy') == key),
            'More than one affected finding. Keep the original hold')
    job = dict(role='coverage', revision=context['revision'], original=original, claim=candidate, conditions=inputs)
    if profile:
        job['profile'] = profile
    job['token'] = fingerprint([FORMAT, context, edit, job])
    record = dict(key=key, stage='coverage', edit=edit, suspended=old)
    if response is None:
        jobs.append(job)
    else:
        fields(response, 'key token reviewer independent decision source', 'coverage counterexample')
        require(response['token'] == job['token'], 'Stale coverage review')
        require(response['independent'] is True and identity(response['reviewer']) != editor,
                'A separate reviewer must attest independence')
        require(response['decision'] in ('confirmed','disputed','unknown'), 'Invalid coverage decision')
        text(response['source'])
        for field in ('coverage','counterexample'):
            if response['decision'] == 'confirmed' or field in response:
                text(response.get(field))
        record.update(stage=response['decision'], review=response)
    return record


def coverage_set(session, report, raw, suspended, key):
    """Derive the entire work family before considering any proposed links."""
    import program
    require(suspended and key in suspended, 'Select a suspended FAIL from program --export')
    checks = {r['key']:r for r in report['checks']}
    old = checks[key]
    original = suspended[key]
    actions = {k:suspended.get(k, r) for k,r in raw.items() if k in suspended or r['category'] in audit.ACTION}
    families = audit.work_groups(actions.values())
    family = families[audit.same_work(original)[2]]
    members = [k for k,r in actions.items() if k != key and
               (checks[k].get('heldBy') == key or families[audit.same_work(r)[2]] == family)]
    blockers = []
    if session['status'] != 'stopped' or program.unresolved(session):
        blockers.append('Finish the queue and retry unavailable assignments first')
    prior = old.get('independentReview')
    if prior and prior['decision'] != 'confirmed':
        blockers.append(key + ': an earlier objection remains open')
    try:
        focus, inputs = program.late_focus(session, old, linked=True)
    except ValueError as error:
        blockers.append(key + ': ' + str(error))
        focus = inputs = None
    if not members and focus and not blockers:
        existing = program.bound_findings(raw.values(), focus)
        blockers.append('No matching work. Check '+', '.join(existing) if existing else
                        'Missing bound finding. Request program --revisit-obligation '+key)
    claims = []
    selected = {key,*members}

    def comparable_claim(row):
        # Only a new acceptance case or an explicitly reviewed refinement
        # may differ within the same action. Compare the unfiltered inputs too.
        return {k:v for k,v in row.items() if k not in
                ('key','level','ceiling','challenge','catalogDecision','obligation','flow','aspect','acceptance')}

    for k in members:
        row, claim = checks[k], raw[k]
        try:
            require(not row.get('relatedChecks'), 'Resolve conflicts with program --conflicts and --bind from primary evidence')
            require(row.get('decision') == 'confirmed' and row.get('challenge')
                    and row.get('quality',{}).get('rule') is True,
                    'Need a confirmed challenge. Inspect verdict and evidence in program --export')
            require(row.get('heldBy') == key, 'Check separate hold or work scope in program --export')
            require(claim.get('flow',old.get('flow')) == old.get('flow')
                    and comparable_claim(original) == comparable_claim(claim),
                    'Different scope, source, effect or fix')
            bound, _ = program.late_focus(session, old, k, linked=True)
            require(claim.get('obligation') == bound['obligation'], 'Different obligation or source')
            require('aspect' not in old or 'aspect' in row, 'Missing original aspect or its explicit refinement')
            require('guarantee' not in old or row.get('guarantee') == old['guarantee'],
                    'Old guarantee has no matching replacement')
            if 'guarantee' in row:
                require(set(row['guarantee']['checks']) <= selected, 'Guarantee includes another subject')
            claims.append(dict(claim,guarantee=row['guarantee']) if 'guarantee' in row else claim)
        except ValueError as error:
            blockers.append(k + ': ' + str(error))
    roots = [checks[k].get('rootCause') for k in members]
    if prior and 'rootCause' in prior:
        roots.append(prior['rootCause'])
    if any(root != roots[0] for root in roots):
        blockers.append('Different root causes. Reconcile separately')
    if claims and not any(c['acceptance'] == original['acceptance'] for c in claims):
        blockers.append('No verified check preserves the original acceptance criterion')
    cases = [r for r in report.get('scenarioCoverage',{}).get('results',[])
             if selected.intersection(r.get('refs',[]))]
    result = dict(key=key,members=members,blockers=blockers,
                  checks=[{k:r[k] for k in ('key','target','paths','id','aspect','source','decision','heldBy',
                                            'pendingObligations','obligation','flow') if k in r}
                          for r in checks.values() if r['key'] in selected])
    if not blockers:
        result['edit'] = dict(key=key,token=session['seal'],editor='',replacements=members,
                              authors=dict.fromkeys([key,*members],''),
                              verifiers=dict.fromkeys(([key] if prior else [])+members,''))
    job = dict(role='coverage',revision=report['revision'],original=original,claims=claims,
               conditions=inputs,scenarios=cases)
    if 'flow' in old:
        job['flow'] = next(f for f in session['flows']['flows'] if f['id']==old['flow'])
    if 'guarantee' in old:
        job['originalGuarantee'] = old['guarantee']
    return result, job


def review_set(context, preview, job, edit, response, profile, jobs, old):
    """Require an independent decision for each edge and the entire set."""
    require(not preview['blockers'], ' · '.join(preview['blockers']))
    fields(edit,'key token editor authors verifiers replacements')
    require(edit['token'] == context['session'] and edit['replacements'] == preview['members'],
            'Stale or incomplete replacement set. Inspect revise --coverage')
    participants = {identity(edit['editor'])}
    for role in ('authors','verifiers'):
        people = edit[role]
        require(isinstance(people,dict) and people.keys() == preview['edit'][role].keys(),
                'Identify every participant in '+role)
        participants.update(identity(person) for person in people.values())
    require(set(map(identity,edit['authors'].values())).isdisjoint(map(identity,edit['verifiers'].values())),
            'Claim authors cannot verify the same work')
    if profile:
        job['profile'] = profile
    job['token'] = fingerprint([FORMAT,context,edit,job])
    record = dict(key=old['key'],stage='coverage',edit=edit,suspended=old)
    if response is None:
        jobs.append(job)
        return record
    fields(response,'key token reviewer independent decision source','coverage counterexample links')
    require(response['token'] == job['token'], 'Stale coverage review')
    require(response['independent'] is True and identity(response['reviewer']) not in participants,
            'Use a new reviewer independent of every author, verifier and editor')
    require(response['decision'] in ('confirmed','disputed','unknown'), 'Invalid coverage decision')

    def evidence(value):
        require(any(c.isalnum() for c in comparable(text(value))), 'Give concrete evidence for coverage')

    evidence(response['source'])
    if response['decision'] == 'confirmed':
        evidence(response.get('coverage'))
        evidence(response.get('counterexample'))
        links = indexed(response.get('links'))
        require(links.keys() == set(preview['members']), 'Review every replacement exactly once')
        for claim in job['claims']:
            link = links[claim['key']]
            relation = 'same' if claim.get('aspect') == old.get('aspect') else 'refines'
            fields(link,'key originalAspect aspect relation decision source coverage'
                   + (' refinement' if relation=='refines' else ''))
            require(link['decision']=='confirmed' and link['originalAspect']==old.get('aspect')
                    and link['aspect']==claim.get('aspect') and link['relation']==relation,
                    'Confirm the exact aspect or justify its refinement')
            if relation == 'refines':
                evidence(link['refinement'])
            evidence(link['source'])
            evidence(link['coverage'])
    record.update(stage=response['decision'],review=response)
    return record


def step(context, rows, decisions, checks, bounds, edits, reviews, profile=None, *, session=None, suspended=None, report=None):
    """Project a single editorial round. Inputs other than responses come from the coordinator."""
    pending, judgments = indexed(edits), indexed(reviews)
    raw = {r['key']:r for r in rows}
    records, jobs = {}, []
    linked = set()
    sets = {k:coverage_set(session, report, raw, suspended, k)
            for k,edit in pending.items() if 'replacements' in edit}
    projected = {r['key']:r for r in checks}
    for check in checks:
        key = check['key']
        if key in sets:
            preview, job = sets[key]
            require(linked.isdisjoint(preview['members']), 'Overlapping replacements')
            linked.update(preview['members'])
            record = records[key] = review_set(context, preview, job, pending.pop(key),
                                                judgments.pop(key,None), profile, jobs, check)
            if record['stage']=='confirmed':
                del raw[key]
            continue
        if suspended and key in suspended and 'replacement' in pending.get(key, {}):
            edit = pending.pop(key)
            replacement = text(edit['replacement'])
            require(replacement not in linked, 'Repeated replacement')
            linked.add(replacement)
            record = records[key] = coverage_review(
                session, context, projected, suspended[key], raw.get(replacement),
                edit, judgments.pop(key, None), profile, jobs)
            if record['stage'] == 'confirmed':
                # Retire only this hold in the projection. Recompute every other
                # objection from the untouched observations and original verdicts.
                del raw[key]
            continue
        if not check.get('revisionNeeds'):
            continue
        record = records[key] = dict(key=key, stage='manual')
        if 'heldBy' in check or check.get('relatedChecks'):
            continue
        claim, first = raw[key], decisions[key]
        needs = check['revisionNeeds']
        replace = []
        editor_job = dict(role='edit',revision=context['revision'],claim=claim,objection=first)
        if needs == ['rule'] and check['id'].startswith('project/'):
            record['originalBasis'] = claim['basis']
        elif (claim.get('challenge') and set(needs) <= ACTION_FIELDS.keys()
              and all(first['quality'][k] for k in ('supported','priority','rule'))):
            replace = [ACTION_FIELDS[k] for k in needs]
            editor_job['replace'] = replace
            record['originalAction'] = {k:claim[k] for k in replace}
        else:
            continue
        record.update(stage='edit',originalReview=first)
        if profile:
            editor_job['profile'] = profile
        editor_job['token'] = fingerprint([FORMAT,context,editor_job])
        edit = pending.pop(key,None)
        if edit is None:
            jobs.append(editor_job)
            continue
        fields(edit,'key token editor','basis fix acceptance nextCheck')
        identity(edit['editor'])
        require(edit['token']==editor_job['token'], 'Stale amendment')
        record['edit'] = edit
        if 'nextCheck' in edit:
            fields(edit,'key token editor nextCheck')
            text(edit['nextCheck'])
            record['stage'] = 'question'
            continue
        candidate = amended(claim,edit,replace,bounds)
        # Only the current proposal goes to the new judge. No prior verdict or edit history.
        job = dict(role='review',revision=context['revision'],claim=candidate)
        if profile:
            job['profile'] = profile
        job['token'] = fingerprint([FORMAT,context,edit,job])
        record['stage'] = 'review'
        response = judgments.pop(key,None)
        if response is None:
            jobs.append(job)
            continue
        verdict = check_review(job,response,edit['editor'],first)
        record.update(stage=verdict['decision'],review=response)
        # Even a failed second review must be reflected in the question queue.
        raw[key] = candidate
        decisions[key] = verdict
    require(not pending and not judgments, 'Unexpected amendment or review')
    result = dict(format=FORMAT,context=context,jobs=jobs,records=list(records.values()),
                  counts=dict(Counter(r['stage'] for r in records.values())))
    return result, list(raw.values())


def run(session, revision, plan, project=None, edits=None, reviews=None, export=False, *, coverage=None):
    """The original session is always the authority. Never import a modified worksheet."""
    import program
    require(isinstance(session,dict) and session.get('format')==program.FORMAT
            and isinstance(plan,dict) and revision, 'Expected a saved program, map and revision')
    options = {} if project is None else dict(project=project)
    original = program.program(session, report=True, expected_revision=revision, expected_map=plan, **options)
    context = dict(revision=revision,session=session['seal'],map=fingerprint(plan),
                   catalog=original['digest'],project=original['projectId'])
    suspended = {}
    rules,data = program.review_inputs(deepcopy(session), suspended=suspended)
    rows,profiles,notes,decisions = data
    if coverage is not None:
        require(edits is None and reviews is None and not export, 'Inspect --coverage alone with the original context')
        return coverage_set(session,original,{r['key']:r for r in rows},suspended,coverage)[0]
    sheet,rows = step(context,rows,decisions,original['checks'],session.get('depthPlan',{}).get('bounds'),
                      [] if edits is None else deepcopy(edits),[] if reviews is None else deepcopy(reviews),
                      program.review_profile(deepcopy(project)),session=session,suspended=suspended,report=original)
    if not export:
        return sheet
    # Supply the original basis before export builds the observation index.
    records = {}
    for record in sheet['records']:
        if record['stage'] not in ('edit','manual'):
            linked = 'suspended' in record and record['stage'] == 'confirmed'
            if linked and 'replacements' in record['edit']:
                # Keep the full decision once in amendments. Carry the relevant
                # link on each piece of evidence, even after a backlog merge.
                for link in record['review']['links']:
                    edit = dict(record['edit'],replacement=link['key'])
                    review = dict(record['review'],links=[link])
                    records[link['key']] = dict(record,edit=edit,review=review)
            else:
                records[record['edit']['replacement'] if linked else record['key']] = record
    for row in rows:
        if row['key'] in records:
            row['amendment'] = records[row['key']]
    retired = {r['key'] for r in records.values() if 'suspended' in r and r['stage']=='confirmed'}
    if retired and session.get('guarantees'):
        # Keep the old group with the historical record. Only live members
        # participate in coverage and the owner scope of the revised view.
        session = dict(session,guarantees=[
            dict(g,checks=[k for k in g['checks'] if k not in retired]) for g in session['guarantees']])
    result = program.export(session,(rows,profiles,notes,decisions),rules)
    result['amendments'] = {k:v for k,v in sheet.items() if k!='jobs'}
    for row in result['checks']:
        record = row.get('amendment')
        if not record:
            continue
        if record['stage']=='question':
            row['nextCheck'] = record['edit']['nextCheck']
        if record['stage']=='review':
            row['nextCheck'] = ('Повторно и независимо проверить новую формулировку задачи.'
                                if 'originalAction' in record else
                                'Повторно и независимо проверить предложенное основание.')
    # Catch accidental edits or mixing a different projection into a handoff.
    result['amendments']['digest'] = projection_digest(result)
    return result


def projection_digest(report):
    section = report['amendments']
    return fingerprint(dict(report, amendments={k:v for k,v in section.items() if k!='digest'}))


def validate_projection(report):
    section = report.get('amendments')
    if 'amendments' not in report:
        require(not any(isinstance(r,dict) and 'amendment' in r for r in array(report.get('checks'))),
                'Missing amendment history')
        return
    fields(section,'format context records counts digest')
    require(section['format']==FORMAT and section['digest']==projection_digest(report),
            'Changed amendment export. Replay from the original session')


def configure(actions):
    from program import Once
    parser=actions.add_parser('revise', description='Review amendments and late obligation coverage. '
                              'Inspect --coverage KEY before preparing --edits. See revise.md.')
    parser.add_argument('--revision',action=Once,required=True)
    parser.add_argument('--expect-map',action=Once,type=Path,required=True)
    parser.add_argument('--coverage',action=Once,metavar='KEY',
                        help='Inspect a late hold, all related checks, blockers and the required edit')
    for name in ('project','edits','reviews'):
        parser.add_argument('--'+name,action=Once,type=Path)
    output=parser.add_mutually_exclusive_group()
    output.add_argument('--export',action='store_true')
    output.add_argument('--html',action='store_true')


def command(args,session,read):
    def load(path):
        if path:
            values=read(path)
            array(values)
            return values
    result=run(session,args.revision,read(args.expect_map),read(args.project) if args.project else None,
               load(args.edits),load(args.reviews),args.export or args.html,coverage=args.coverage)
    if args.html:
        from audit_view import render
        return render(result)
    return result


def history(row):
    """Use the same wording in the audit and both backlog renderers."""
    if 'amendment' not in row:
        return
    item = row['amendment']
    if isinstance(item,dict) and 'suspended' in item:
        old = item['suspended']
        new = item['edit'].get('replacement') or ', '.join(item['edit']['replacements'])
        stage = item['stage']
        require(old['key'] == item['key'] and row.get('key') == (new if stage=='confirmed' else old['key']),
                'Invalid replacement history')
        yield 'Сверка охвата', old['key'] + ' → ' + new + ' · ' + stage
        if stage == 'confirmed':
            yield 'Исходная проверка в истории', old['reportedStatus'] + ' · ' + old['source']
            if 'independentReview' in old:
                yield 'Прежняя сверка', old['independentReview']['decision'] + ' · ' + old['independentReview']['source']
            for link in item['review'].get('links', []):
                yield 'Охват проверки ' + new, link['coverage'] + ' · ' + link['source']
                if 'refinement' in link:
                    yield 'Уточнение аспекта', link['refinement']
            yield 'Охват', item['review']['coverage']
            yield 'Контрпример охвата', item['review']['counterexample']
        if 'review' in item:
            yield 'Основание сверки охвата', item['review']['source']
        return
    require(isinstance(item,dict) and item.get('key')==row.get('key'), 'Invalid amendment history')
    labels = dict(question='Открытый вопрос',review='Ждёт повторной сверки',
                  confirmed='Подтверждено',disputed='Оспорено',unknown='Недостаточно данных')
    stage = text(item.get('stage'))
    first = item.get('originalReview')
    require(stage in labels and isinstance(first,dict), 'Invalid amendment stage')
    if 'originalAction' in item:
        old = item['originalAction']
        require(isinstance(old,dict) and old and old.keys() <= ACTION_LABELS.keys(),
                'Invalid action history')
        yield 'Уточнение задачи', labels[stage]
        for name in old:
            yield 'Первоначальная версия · '+ACTION_LABELS[name], text(old[name])
    else:
        basis = item.get('originalBasis')
        fields(basis,'promise at')
        yield 'Уточнение основания', labels[stage]
        yield 'Первоначальная версия', text(basis['promise'])+' · '+text(basis['at'])
    yield 'Первое возражение', text(first.get('source'))
    if stage in ('question','review'):
        yield 'Повторная сверка', 'Решения пока нет'
    if first.get('counterexample') != row.get('counterexample'):
        yield 'Первый контрпример', text(first.get('counterexample'))
    if 'originalAction' in item and stage!='question' and not old.keys() <= row.keys():
        edit = item.get('edit')
        require(isinstance(edit,dict),'Expected proposed action')
        for name in old:
            yield 'Предложенная версия · '+ACTION_LABELS[name], text(edit.get(name))
    elif stage=='review':
        edit = item.get('edit')
        require(isinstance(edit,dict),'Expected proposed basis')
        basis = edit.get('basis')
        fields(basis,'promise at')
        yield 'На сверке', text(basis['promise'])+' · '+text(basis['at'])
