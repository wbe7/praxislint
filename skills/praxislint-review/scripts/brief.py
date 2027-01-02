"""Render an engineer's findings and, optionally, an unchanged program export."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from assessment import PRECEDENCE, array, fields, require, strings, text
import backlog
import review_status
from handoff import checked_index, cited_addresses, effect_identity
from depth import location
import praxislint as pl

FORMAT = 'praxislint-brief-1'
NOTES = 'praxislint-notes-1'
TASK = 'key target basis source cause consequence priority reason fix acceptance counterexample'
STATUS = ('PAUSED', 'INCOMPLETE', 'COMPLETE_WITH_GAPS', 'COMPLETE')


def task_position(task, field):
    # Never print a user-supplied ref or a raw malformed location in an error.
    prefix = task['key'] + '.' + field
    ref = task.get('ref', '')
    if isinstance(ref, str) and re.fullmatch(r'F[0-9]{1,12}\.[0-9]{1,12}@[a-f0-9]{20}', ref):
        prefix += ' · ' + ref.partition('@')[0]
    return prefix


def task_location(task, field, lang):
    from evidence import safe_path
    value = task.get(field)
    try:
        location(value)
    except ValueError:
        path, _, line = value.rpartition(':') if isinstance(value, str) else ('', '', '')
        where = task_position(task, field)
        if path and not safe_path(path):
            if re.fullmatch('[1-9][0-9]{0,7}', line):
                where += ' · …:' + line
            hint = ('Путь исключён или недопустим. Сохраните исходный путь для ручной сверки. '
                    'Не подставляйте сокращённое имя.' if lang == 'ru' else
                    'Restricted or invalid path. Keep the original path for manual review. '
                    'Do not substitute a shorter name.')
        else:
            hint = ('Нужен формат file:line с одним номером строки от 1 до 99999999 без ведущих нулей.'
                    if lang == 'ru' else
                    'Expected file:line with a single line number from 1 to 99999999 and no leading zeros.')
        if field == 'at':
            hint += (' Сверьте ref и source этого наблюдения в --program.'
                     if lang == 'ru' else ' Check ref and this observation’s source in --program.')
        raise ValueError(where + ' · ' + hint) from None


def bind_address(task, row, lang):
    # Only the existing binding parser decides membership. No worktree reads,
    # suffix matching or proposals based on another observation's coordinates.
    addresses = cited_addresses(row['source'], binding=True)
    path, _, number = task['at'].rpartition(':')
    spans = [(first,last) for name,first,last in addresses if name == path]
    if any(first <= int(number) <= last for first,last in spans):
        return addresses
    where = task_position(task, 'at') + ' · ' + task['at']
    hint = ('Сверьте ref и source этой проверки в --program. Нужна одна подтверждённая строка того же файла.'
            if lang == 'ru' else
            'Check ref and this observation’s source in --program. Use one supported line of the same file.')
    if spans:
        ranges = ', '.join(str(a) if a == b else f'{a}-{b}' for a,b in spans[:3])
        hint += (' Указанные строки' if lang == 'ru' else ' Cited lines') + ' · ' + ranges
        if len(spans) > 3:
            hint += ' …'
    elif not addresses:
        hint += (' Нет допустимой привязки. Оставьте вопрос открытым для ручной сверки.'
                 if lang == 'ru' else ' No eligible coordinates. Keep the question open for manual review.')
    raise ValueError(where + ' · Address absent · ' + hint)


def validate_topics(topics):
    """Optional reviewer notes, independent of catalog and program coverage."""
    seen = set()
    for topic in array(topics):
        fields(topic, 'name scope items')
        key = text(topic['name']), text(topic['scope'])
        require(key not in seen, 'Repeated topic in the same scope')
        seen.add(key)
        require(array(topic['items']), 'Expected at least one topic item')
        items = set()
        for item in topic['items']:
            fields(item, 'name scope status reason', 'source action')
            for value in item.values():
                text(value)
            key = text(item['name']), text(item['scope'])
            require(key not in items, 'Repeated item in the same topic and scope')
            items.add(key)
            status = item['status']
            require(status in PRECEDENCE, 'Expected a review status for each topic item')
            require('source' in item or status in ('UNKNOWN', 'SKIPPED'), 'Missing topic item source')
            require('action' in item or status in ('PASS', 'N/A'), 'Missing topic item action')


def validate_notes(notes, codes):
    fields(notes, 'format lang revision scope limits tldr keep risks first areas gaps tasks roadmap', 'residual topics')
    require(notes['format'] == NOTES, 'Expected ' + NOTES)
    require(notes['lang'] in ('ru', 'en'), 'Use ru or en for lang')
    for field in ('revision', 'scope', 'limits', 'tldr', 'first'):
        text(notes[field])
    for field in ('keep', 'risks', 'gaps'):
        strings(notes[field])
    areas = notes['areas']
    require(isinstance(areas, dict) and areas and areas.keys() <= set(codes),
            ('В areas допустимы только коды каталога. Для разбора по темам используйте topics.'
             if notes['lang'] == 'ru' else
             'Expected findings indexed by catalog area. Use topics for requested breakdowns.'))
    for finding in areas.values():
        text(finding)
    validate_topics(notes.get('topics', []))
    keys = set()
    for task in array(notes['tasks']):
        require(isinstance(task, dict), 'Expected task')
        key = task.get('key')
        require(isinstance(key, str) and re.fullmatch('T[1-9][0-9]*', key) and key not in keys,
                'Expected unique T1, T2, ...')
        keys.add(key)
        task_location(task, 'at' if 'ref' in task else 'source', notes['lang'])
        fields(task, 'key ref at reason counterexample' if 'ref' in task else TASK)
        for value in task.values():
            text(value)
        if 'ref' not in task:
            require(task['priority'] in ('P0', 'P1', 'P2', 'P3'), 'Expected P0 to P3')
    roadmap = notes['roadmap']
    fields(roadmap, 'next later')
    strings(roadmap['next'])
    for step in array(roadmap['later']):
        fields(step, 'action reason source trigger')
        for value in step.values():
            text(value)


def proposal_identity(row, link, addresses):
    """Compare observations independently of the rule ID and the author's chosen line."""
    text(link['scope'])
    text(link['target'])
    strings(link['paths'])
    profile = row.get('profile', {})
    require(isinstance(profile, dict), 'Expected audit profile')
    entries = array(profile.get('entries', []))
    require(all(isinstance(entry, dict) for entry in entries), 'Expected audit path')
    components = frozenset(text(e['component']) for e in entries if 'component' in e)
    return effect_identity(link), components, addresses


def reconcile(data):
    """Derive the disposition from checks and backlog, never from a writer's flag."""
    import program

    report = data.get('program', {})
    board = data.get('backlog', {})
    evidence = {}
    for item in board.get('items', []):
        for row in item['evidence']:
            if row['category'] != 'initiative':
                key = text(row.get('key'))
                require(key not in evidence, 'Ambiguous backlog reference')
                evidence[key] = item
    checks = {}
    for row in report.get('checks', []):
        require(isinstance(row, dict), 'Expected check')
        key = text(row.get('key'))
        require(key not in checks, 'Repeated check reference')
        checks[key] = row
    index = checked_index(report)
    modern = 'causeRefVersion' in report
    if index is None:
        index = {}
    else:
        require(index.keys() <= checks.keys(), 'Invalid cause index')
        required = {k for k, r in checks.items()
                    if 'cause' in r or 'reportedAction' in r or r.get('challenge') or r.get('heldBy')}
        require((evidence.keys() | required) <= index.keys(), 'Missing action observation')
    aliases = {}
    standalone = []
    for task in data['tasks']:
        if 'ref' in task:
            require(modern, 'Legacy cause reference. Re-export and check the component and basis before selecting a new ref')
            ref = task['ref']
            require(ref not in aliases, 'Repeated proposal')
            aliases[ref] = task
        else:
            standalone.append(dict(task, readyForHandoff=False))
    data['tasks'] = standalone
    causes = []
    seen = set()
    picked = set()

    def remember(row):
        key = tuple(text(row[k]) for k in ('target', 'cause', 'consequence'))
        require(key not in seen, 'Repeated cause. Use one task or distinguish the objects and effects')
        seen.add(key)

    reference = program.cause_ref if modern else program.legacy_cause_ref
    for key, claim in index.items():
        row = checks[key]
        fields(claim, 'ref cause consequence', 'draft')
        if 'reportedAction' in row:
            import audit
            original = row['reportedAction']
            fields(original, 'category cause consequence')
            require(modern and original['category'] in audit.ACTION and row.get('pendingObligations')
                    and row.get('status') == 'UNKNOWN' and row.get('category') == 'question'
                    and not row.get('decision') and key not in evidence and 'draft' not in claim,
                    'Invalid suspended observation')
            require(all(original[k] == claim[k] for k in ('cause', 'consequence')), 'Original cause mismatch')
        for name in ('cause', 'consequence'):
            text(claim[name])
            require(row.get(name, claim[name]) == claim[name], 'Cause mismatch')
        require(all(k in row for k in ('scope', 'target', 'paths', 'id', 'source'))
                and claim['ref'] == reference(report, row, claim), 'Changed observation')
        task = aliases.pop(claim['ref'], None)
        link = {k: row[k] for k in ('key', 'scope', 'target', 'paths', 'id', 'source')}
        link.update(ref=claim['ref'], cause=claim['cause'], consequence=claim['consequence'],
                    review=row.get('decision') or 'unchecked')
        if 'reportedAction' in row:
            link['review'] = 'suspended'
            if 'independentReview' in row:
                link['priorReview'] = deepcopy(row['independentReview'])
        if task:
            addresses = bind_address(task, row, data['lang'])
            link.update(proposal=task['key'], reason=task['reason'], at=task['at'],
                        authorCounterexample=task['counterexample'])
        if 'draft' in claim:
            draft = claim['draft']
            fields(draft, 'priority fix acceptance')
            require(row.get('decision') == 'pending' and row.get('category') == 'question'
                    and not row.get('heldBy') and draft['priority'] in ('P0','P1','P2','P3'),
                    'Unexpected pending proposal')
            text(draft['fix'])
            text(draft['acceptance'])
            if task:
                identity = proposal_identity(row, link, addresses)
                require(identity not in picked, 'Duplicate proposal for the same effect')
                picked.add(identity)
                basis = row.get('basis') or row.get('obligation')
                standalone.append(dict(task, **draft, target=row['target'], source=task['at'],
                                       basis=row['id'] + (' · ' + compact(basis) if basis else ''),
                                       cause=claim['cause'], consequence=claim['consequence'],
                                       readyForHandoff=False))
        if key in evidence:
            item = evidence[key]
            link.update(backlogKey=item['key'], state='ready' if item['readyForHandoff'] else 'held',
                        blockers=item['handoffBlockers'], acceptance=row['acceptance'])
        elif row.get('category') == 'question':
            link.update(state='clarify' if row.get('decision') == 'disputed' else 'open',
                        action=text(row.get('nextCheck')))
        else:
            link.update(state='no-project', action='program --project')
        causes.append(link)
        # Several checks can legitimately support the same root cause.
        seen.add(tuple(text(link[k]) for k in ('target', 'cause', 'consequence')))
    if aliases:
        task = next(iter(aliases.values()))
        hint = ('Ссылка устарела или не найдена. Сверьте ref, объект и ревизию в --program.'
                if data['lang'] == 'ru' else 'Unknown or stale proposal reference. Check the object and revision in --program.')
        raise ValueError(task_position(task, 'ref') + ' · ' + task['at'] + ' · ' + hint)
    residual_keys = set()
    for task in standalone:
        if 'ref' not in task:
            remember(task)
            causes.append(dict(key=task['key'], target=task['target'], source=task['source'],
                               cause=task['cause'], consequence=task['consequence'], state='proposal'))
    for row in array(data.pop('residual', [])):
        fields(row, 'key target source cause consequence action', 'reason trigger')
        for value in row.values():
            text(value)
        location(row['source'])
        require(re.fullmatch('R[1-9][0-9]*', row['key']) and row['key'] not in residual_keys,
                'Expected unique R1, R2, ...')
        residual_keys.add(row['key'])
        remember(row)
        require(('trigger' in row) == ('reason' in row), 'A deferral needs both reason and trigger')
        causes.append(dict(row, state='deferred' if 'trigger' in row else 'open'))
    data['causes'] = causes


def attach(data, report, project, rules, codes, previous):
    require(isinstance(report, dict) and report.get('format') == 'praxislint-report-1'
            and report.get('mode') in ('quick', 'standard', 'deep', 'full', 'exhaustive')
            and report.get('completion') in STATUS, 'Expected program --export')
    require(report.get('revision') == data['revision'] and report.get('digest') == data['digest'],
            'Different revision or catalog')
    for field, key, expected in (('rules', 'id', [r['id'] for r in rules]), ('areas', 'code', codes)):
        rows = array(report.get(field))
        require(all(isinstance(row, dict) for row in rows) and
                [row.get(key) for row in rows] == expected, 'Incomplete program ' + field)
    for name in ('checks', 'blockers', 'gaps', 'untouched', 'criticalRemaining', 'missingVerdicts'):
        array(report.get(name))
    require(isinstance(report.get('byKind'), dict), 'Missing program coverage')
    require(report['mode'] != 'exhaustive' or 'expected' in report,
            'Older Exhaustive export without object coverage. Use its original distribution')
    if report['completion'] in ('COMPLETE', 'COMPLETE_WITH_GAPS'):
        require(not any(report.get(k) for k in (
            'blockers', 'untouched', 'missingVerdicts', 'criticalRemaining', 'unavailable')),
            'Outstanding work in a completed program')
    if report['completion'] == 'COMPLETE':
        require(not any(report.get(k) for k in ('limitedEvidence', 'unconfirmed', 'gaps', 'windowConflicts', 'profileConflicts', 'conflicts')),
                'Evidence gaps in a COMPLETE program')
    if 'expected' in report:
        expected = report['expected']
        require(isinstance(expected, dict) and isinstance(expected.get('counts'), dict)
                and type(expected.get('open')) is int and expected['open'] >= 0
                and isinstance(expected.get('objects'), list), 'Missing expected checks')
        require(not expected['open'] or report['completion'] in ('PAUSED', 'INCOMPLETE'),
                'Unstarted checks in a completed program')
    require('projectId' in report, 'Missing program projectId')
    if report['projectId'] is None:
        require(project is None, 'Cannot add a project after the audit')
        from revise import validate_projection
        validate_projection(report)
    else:
        require(isinstance(project, dict) and project.get('id') == report['projectId'],
                'Supply the original --project for this program')
        # Let the existing review gate handle disputed claims, open questions and merges.
        try:
            data['backlog'] = backlog.build(report, project, previous)
        except (AttributeError, KeyError, TypeError, IndexError) as exc:
            raise ValueError('Malformed program or project') from exc
    if 'mandates' in report:
        from expected import validate_mandates
        validate_mandates(report)
    data.update(program=deepcopy(report), completion=report['completion'])
    data['coverageSummary'] = review_status.coverage(report)
    board = data.get('backlog')
    data['entryConflicts'] = board['entryConflicts'] if board else list(review_status.conflicts(report))
    data['investigations'] = board['investigations'] if board else review_status.investigations(report)


def build(notes, report=None, project=None, previous=None):
    rules = pl.load()[2]
    codes = list(dict.fromkeys(r['id'].split('-')[0] for r in rules))
    validate_notes(notes, codes)
    data = deepcopy(notes)
    data.update(format=FORMAT, digest=pl.digest(), completion='SAMPLE',
                areas={code: notes['areas'].get(code, 'SKIPPED') for code in codes})
    require(previous is None or project is not None, 'Use --previous with --project')
    if report is not None:
        attach(data, report, project, rules, codes, previous)
    else:
        require(project is None, 'Use --project only with --program')
        require(not any('ref' in task for task in data['tasks']), 'Use --program with proposal references')
        data['sampleWarning'] = (
            'This sample is unlinked. It omits program coverage and handoff decisions. '
            'For a program report supply --program and the original --project if used.'
            if data['lang'] == 'en' else
            'Выборка не связана с программой. В ней нет данных о покрытии программы и допуске к передаче. '
            'Для отчёта по программе укажите --program и исходный --project, если он использовался.')
    reconcile(data)
    return data


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def sections(data):
    """All headings are local. All values, even identifiers, are untrusted data."""
    def label(ru, en):
        return en if data['lang'] == 'en' else ru

    def listing(values):
        return [('', v) for v in values] or [('', '—')]

    report = data.get('program')
    summary = [('', data['tldr']), (label('Первый шаг автора', 'Suggested first step'), data['first']),
               (label('Статус', 'Status'), data['completion'])]
    if not report or report['mode'] != 'quick':
        summary.append((label('Ограничения', 'Limitations'), data['limits']))
        if data['keep']:
            summary.append((label('Сохранить', 'Keep'), data['keep'][0]))
        if data['roadmap']['later']:
            step = data['roadmap']['later'][0]
            summary.extend([(label('Автор предлагает отложить', 'Suggested deferral'), step['action']),
                            (label('Обоснование', 'Rationale'), step['reason'] + ' · ' + step['source']),
                            (label('Сигнал автора', 'Suggested trigger'), step['trigger'])])
    diff = data.get('backlog', {}).get('comparison', {})
    if diff.get('previous'):
        counts = [label('Прошли приёмку ', 'Passed acceptance ') + str(len(diff['fixed'])),
                  label('Вне среза без приёмки ', 'Absent without acceptance ') + str(len(diff['notObserved'])),
                  label('Вернулось ', 'Returned ') + str(len(diff['returned']))]
        summary.append((label('Повторная приёмка', 'Rechecks'), ' · '.join(counts) + label(
            '. Готовность к выпуску проверьте отдельно.', '. Check release readiness separately.')))
    if 'sampleWarning' in data:
        summary.append((label('Внимание', 'Warning'), data['sampleWarning']))
    if report:
        summary.extend(review_status.decision_summary(data, label))
    yield 'TLDR', summary
    if report:
        if 'nextReview' in report:
            yield label('Продолжение','Continuation'), list(review_status.progress_lines(report, label, data['causes']))
        else:
            remaining = list(review_status.remaining_lines(report, label))
            if remaining:
                yield label('Продолжение','Continuation'), remaining
        if data['investigations']:
            source = data.get('backlog', {'questions':report['checks']})
            yield label('Расследовать до передачи','Investigate before handoff'), list(
                review_status.investigation_rows(data['investigations'], source, label))
    yield label('Границы проверки', 'Scope'), [
        (label('Ревизия', 'Revision'), data['revision']),
        (label('Объект и цель', 'Purpose and scope'), data['scope']),
        (label('Ограничения', 'Limitations'), data['limits']),
        (label('Каталог', 'Catalog'), data['digest'])]
    yield label('Сохранить', 'Keep'), listing(data['keep'])
    yield label('Главные риски', 'Main risks'), listing(data['risks'])
    yield label('Направления в выборке', 'Sample by area'), list(data['areas'].items())
    yield label('Пробелы и следующие проверки', 'Gaps and next checks'), listing(data['gaps'])
    if report and report.get('profileConflicts'):
        warnings = []
        for conflict in array(report['profileConflicts']):
            require(isinstance(conflict, dict), 'Invalid fact conflict')
            sources = array(conflict.get('sources'))
            require(all(isinstance(s, dict) for s in sources), 'Invalid fact sources')
            detail = [f"{text(s.get('fact'))}={s.get('value')} · {text(s.get('source'))}" for s in sources]
            warnings.append((text(conflict.get('target')), ' · '.join(detail + [text(conflict.get('nextCheck'))])))
        yield label('Противоречия в профиле', 'Conflicting profile facts'), warnings
    if report and report.get('windowConflicts'):
        warnings = []
        for conflict in array(report['windowConflicts']):
            require(isinstance(conflict, dict), 'Invalid event window conflict')
            sources = array(conflict.get('sources'))
            require(all(isinstance(s, dict) for s in sources), 'Invalid event window sources')
            detail = [*strings(conflict.get('events')),
                      *(text(s.get('eventSource')) for s in sources),
                      text(conflict.get('nextCheck'))]
            warnings.append((text(conflict.get('target')), ' · '.join(detail)))
        yield label('Противоречия в окнах событий', 'Conflicting event windows'), warnings
    if data['causes']:
        rows = []
        for cause in data['causes']:
            link = [cause['key'], cause.get('proposal'), cause.get('backlogKey'), cause['state']]
            detail = [cause.get('id'), cause['target'], compact(cause['paths']) if cause.get('paths') else '',
                      cause['source'], cause['cause'], cause['consequence'], cause.get('review'),
                      cause.get('reason'), cause.get('trigger'), cause.get('action'),
                      *cause.get('blockers', [])]
            rows.append((' → '.join(filter(None, link)), ' · '.join(filter(None, detail))))
            if 'priorReview' in cause:
                rows.append((cause['key'] + ' · ' + label('Прежняя сверка', 'Prior review'),
                             compact(cause['priorReview'])))
            if 'authorCounterexample' in cause:
                rows.append((cause['proposal'] + ' · ' + label('Контрпример автора', 'Author counterexample'),
                             cause['at'] + ' · ' + cause['authorCounterexample']))
        yield label('Причины и передача', 'Causes and handoff'), rows
    if report and 'causeIndex' not in report:
        yield label('Прежний экспорт', 'Legacy export'), [('', label(
            'Нет индекса причин. Сверьте исходные ответы с вопросами в прежней поставке.',
            'No cause index. Check original replies against questions in the original kit.'))]
    elif report and 'causeRefVersion' not in report:
        yield label('Прежний экспорт', 'Legacy export'), [('', label(
            'Заново экспортируйте сессию и сверьте компонент и основание перед выбором новой ссылки.',
            'Re-export the session and verify the component and basis before selecting a new reference.'))]
    if report and report.get('missingVerdicts') and 'nextReview' not in report:
        yield label('Продолжить сверку', 'Resume review'), [('', label(
            'Сверьте состояние исходной сессии и выданные задания перед независимой проверкой.',
            'Check the original session and outstanding assignments before independent review.'))]
    if report and any(row.get('revisionNeeds') for row in report['checks']):
        yield label('Вернуть на уточнение', 'Return for clarification'), [('', label(
            'Откройте revise на исходной сессии. Для исправленной задачи нужна новая независимая сверка.',
            'Run revise on the original session. Edited tasks require fresh independent review.'))]
    if report and 'mandates' in report:
        register = report['mandates']
        yield label('Обязательные проверки', 'Mandatory checks'), [
            ('reviewed', compact(register['reviewed'])), ('review', register.get('review') or '—'),
            *((entry['id'], compact(entry)) for entry in register['items'])]
    proposals = list(review_status.proposal_counts(data, label))
    if data['tasks'] or 'backlog' not in data:
        proposals.append(('', label('Предложения из заметок требуют независимой проверки. Решение за владельцем.',
                                    'Independent review is required for proposals from notes. The owner decides.')))
    yield label('Предложения', 'Proposals'), proposals
    for task in data['tasks']:
        yield task['key'] + ' · ' + task['priority'], [
            (label('Объект', 'Target'), task['target']),
            (label('Требование', 'Basis'), task['basis']),
            (label('Источник', 'Source'), task['source']),
            (label('Причина', 'Cause'), task['cause']),
            (label('Последствие', 'Consequence'), task['consequence']),
            (label('Почему такой приоритет', 'Priority rationale'), task['reason']),
            (label('Изменение', 'Minimal change'), task['fix']),
            (label('Приёмка', 'Acceptance'), task['acceptance']),
            (label('Контроль', 'Counterexample'), task['counterexample'])]
    yield label('Сейчас', 'Now'), [('', data['first'])]
    yield label('Затем', 'Next'), listing(data['roadmap']['next'])
    later = []
    for step in data['roadmap']['later']:
        later.extend([(label('Действие', 'Action'), step['action']),
                      (label('Основание', 'Reason'), step['reason']),
                      (label('Источник', 'Source'), step['source']),
                      (label('Сигнал автора', 'Suggested trigger'), step['trigger'])])
    yield label('Отложить', 'Later'), later or [('', '—')]
    if report:
        coverage = [(k, compact(report[k])) for k in (
            'mode', 'projectId', 'paths', 'started', 'queued', 'waiting', 'byKind',
            'blockers', 'limitedEvidence', 'conflicts',
            'untouched', 'unconfirmed', 'criticalRemaining', 'missingVerdicts',
            'unavailable', 'excluded') if k in report]
        coverage[:0] = review_status.coverage_labels(data['coverageSummary'], label)
        coverage.append(('gaps', str(len(report['gaps']))))
        if data['entryConflicts']:
            yield label('Неоднозначные входы','Ambiguous entries'), listing(
                list(review_status.conflict_lines(data['entryConflicts'], label)))
        if 'expected' in report:
            coverage.extend(('expected.' + k, compact(report['expected'][k]))
                            for k in ('counts', 'open'))
        coverage.extend(review_status.path_lines(report, label))
        disputes = review_status.gap_disputes(report, label)
        for gap in report['gaps']:
            if gap.get('obligation'):
                promise = gap['obligation']
                dispute = disputes.get(review_status.gap_key(gap))
                coverage.append((gap['id'], ' · '.join([label('Без PASS или FAIL', 'No PASS or FAIL'),
                    gap['target'], *gap['paths'],
                    dispute or review_status.practice_level(gap, label), promise['promise'], promise['source']])))
        yield label('Покрытие программы', 'Program coverage'), coverage
    if 'backlog' in data:
        board = data['backlog']
        yield label('Решения и остаток','Decisions and remaining work'), list(review_status.overview(board, label))
        if diff['previous']:
            rows = [(label('Предыдущий срез', 'Previous snapshot'), diff['previous'])]
            for _, title, value, checks in backlog.recheck_groups(board, label):
                rows.append((title, value))
                rows.extend(checks)
            yield label('Повторная приёмка', 'Rechecks'), rows
        for item in board['items']:
            decision = ('decision' if item['lane'] != 'review' or not item['decision']
                        else label('Прежнее решение на пересмотре', 'Prior decision under review'))
            card = [('readyForHandoff', compact(item['readyForHandoff'])),
                    ('lane', item['lane']), (decision, compact(item['decision']))]
            card.extend(('reviewReasons', reason) for reason in item['reviewReasons'])
            card.extend(('handoffBlockers', reason) for reason in review_status.hold_labels(item['handoffBlockers'],label))
            card.extend(('nextCheck', step) for step in item.get('nextChecks', []))
            for observation in item['evidence']:
                card.extend((k, observation[k]) for k in (
                    'key', 'id', 'target', 'source', 'priority', 'cause', 'consequence', 'fix',
                    'acceptance', 'verification', 'counterexample') if k in observation)
            yield item['key'], card
        yield label('Открытые вопросы программы', 'Open program questions'), listing([
            row['id'] + ' · ' + row['nextCheck'] for row in board['questions']])


def appendices(data):
    # Keep even newly added types of gaps and evidence in the portable views.
    for name in ('program', 'backlog'):
        if name in data:
            yield name, json.dumps(data[name], ensure_ascii=False, allow_nan=False, indent=2)


def markdown(data):
    import brief_view
    return brief_view.markdown(data, sections(data), appendices(data))


def html(data):
    import brief_view
    return brief_view.html(data, dict(sections(data)), appendices(data))


def configure(actions):
    from program import Once
    cli = actions.add_parser('brief', help='Render engineering notes and optional program coverage',
                             description='Read original notes (praxislint-notes-1) on stdin for each output format.')
    cli.add_argument('--program', type=Path, action=Once, help='JSON from program --export')
    cli.add_argument('--project', type=Path, action=Once, help='Original project JSON for that program')
    cli.add_argument('--previous', type=Path, action=Once,
                     help='Previous backlog JSON (praxislint-backlog-1) for this project with --program and --project')
    output = cli.add_mutually_exclusive_group()
    output.add_argument('--html', action='store_true')
    output.add_argument('--markdown', action='store_true')


def command(args):
    def read(path):
        if path is None:
            return None
        value = pl.strict_json(path.read_text(encoding='utf8'))
        require(isinstance(value, dict), 'Expected a JSON object')
        return value

    data = build(pl.strict_json(sys.stdin.read()), read(args.program), read(args.project), read(args.previous))
    return html(data) if args.html else markdown(data) if args.markdown else data
