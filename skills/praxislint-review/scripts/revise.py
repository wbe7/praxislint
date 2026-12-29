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


def step(context, rows, decisions, checks, bounds, edits, reviews, profile=None):
    """Project a single editorial round. Inputs other than responses come from the coordinator."""
    pending, judgments = indexed(edits), indexed(reviews)
    raw = {r['key']:r for r in rows}
    records, jobs = {}, []
    for check in checks:
        if not check.get('revisionNeeds'):
            continue
        key = check['key']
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
    return result, [raw[r['key']] for r in rows]


def run(session, revision, plan, project=None, edits=None, reviews=None, export=False):
    """The original session is always the authority. Never import a modified worksheet."""
    import program
    require(isinstance(session,dict) and session.get('format')==program.FORMAT
            and isinstance(plan,dict) and revision, 'Expected a saved program, map and revision')
    options = {} if project is None else dict(project=project)
    original = program.program(session, report=True, expected_revision=revision, expected_map=plan, **options)
    context = dict(revision=revision,session=session['seal'],map=fingerprint(plan),
                   catalog=original['digest'],project=original['projectId'])
    rules,data = program.review_inputs(deepcopy(session))
    rows,profiles,notes,decisions = data
    sheet,rows = step(context,rows,decisions,original['checks'],session.get('depthPlan',{}).get('bounds'),
                      [] if edits is None else deepcopy(edits),[] if reviews is None else deepcopy(reviews),
                      program.review_profile(deepcopy(project)))
    if not export:
        return sheet
    # Supply the original basis before export builds the observation index.
    records = {r['key']:r for r in sheet['records'] if r['stage'] not in ('edit','manual')}
    for row in rows:
        if row['key'] in records:
            row['amendment'] = records[row['key']]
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
    parser=actions.add_parser('revise')
    parser.add_argument('--revision',action=Once,required=True)
    parser.add_argument('--expect-map',action=Once,type=Path,required=True)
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
               load(args.edits),load(args.reviews),args.export or args.html)
    if args.html:
        from audit_view import render
        return render(result)
    return result


def history(row):
    """Use the same wording in the audit and both backlog renderers."""
    if 'amendment' not in row:
        return
    item = row['amendment']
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
