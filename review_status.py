"""Read-only explanations of the existing coverage and handoff decisions."""
from collections import Counter

from assessment import array, require
from discovery import fingerprint


def coverage(report):
    """Separate units. The same cell can be unstarted and have unknown applicability."""
    summary = dict(requiredGaps=len(report['gaps']),
                   unattemptedRequired=len(report['unattempted']) if 'unattempted' in report else None,
                   paths=report.get('paths'), started=report.get('started'),
                   decidedPaths=sum(bool(p['decided']) for p in report['pathCoverage'])
                   if 'pathCoverage' in report else None)
    if 'expected' in report:
        ledger = report['expected']
        cells = [c for obj in ledger['objects'] for c in obj['checks'].values()]
        summary.update(objectChecks=len(cells), unstarted=sum(c['status']=='SKIPPED' for c in cells),
                       unknownApplicability=sum(c['level']=='unknown' for c in cells),
                       inconclusive=sum(c['status'] in ('UNKNOWN','PARTIAL') for c in cells))
    return summary


def coverage_labels(summary, tr):
    if summary['paths'] is not None:
        yield tr('Пути с попыткой проверки','Paths started'), f"{summary['started']} / {summary['paths']}"
    if summary['decidedPaths'] is not None:
        yield tr('Пути хотя бы с одним PASS или FAIL','Paths with any PASS or FAIL'), (
            f"{summary['decidedPaths']} / {summary['paths']}")
    yield tr('Пары MUST/SHOULD без PASS или FAIL','MUST/SHOULD pairs without PASS or FAIL'), str(summary['requiredGaps'])
    if summary['unattemptedRequired'] is not None:
        yield tr('Из них без попытки','Of these, unattempted'), (
            f"{summary['unattemptedRequired']} / {summary['requiredGaps']}")
    if 'objectChecks' in summary:
        for key, ru, en in [('unstarted','Проверки объектов без попытки','Object checks not started'),
                            ('unknownApplicability','Применимость неизвестна','Applicability unknown'),
                            ('inconclusive','Ячейки с итогом UNKNOWN или PARTIAL','Cells with UNKNOWN or PARTIAL outcome')]:
            yield tr(ru,en), f"{summary[key]} / {summary['objectChecks']}"


def practice_level(row, tr):
    """Read the recorded decision. A ceiling is neither a verdict nor a promise."""
    level = row.get('level')
    if not level:
        return tr('Уровень не указан', 'Level unavailable')
    parts = []
    if row.get('obligation'):
        base = (row.get('catalogDecision') or {}).get('level')
        parts.append(tr('Каталог ', 'Catalog ') + (base.upper() if base else tr('не указан', 'unavailable')))
        parts.append(tr('Для объекта ', 'For this object ') + level.upper())
    elif row.get('pendingObligations'):
        parts.append(tr('Прежний уровень ', 'Earlier level ') + level.upper())
    elif level == 'na':
        parts.append(tr('Вне области', 'Out of scope'))
    elif level == 'unknown':
        parts.append(tr('Применимость неизвестна', 'Applicability unknown'))
    else:
        parts.append(level.upper())
    if row.get('ceiling', level) != level:
        parts.append(tr('Возможный уровень ', 'Possible level ') + row['ceiling'].upper())
    return ' · '.join(parts)


def gap_key(row, rule=None):
    # Both gap and conflict records describe one path. Its labels may differ.
    from audit import subject_key
    path = next(iter(row.get('paths', [])), None)
    return subject_key(row['scope'], row['target'], path), rule or row['id']


def gap_disputes(report, tr):
    """Use only the report's explicit rule links, never infer a dispute from SKIPPED."""
    index = {}
    for group, field, address, action in (
            ('profileConflicts', 'facts', 'source', tr('Сверьте признаки', 'Compare profile facts')),
            ('windowConflicts', 'events', 'eventSource', tr('Сверьте окно и события', 'Compare window and events'))):
        for issue in report.get(group, []):
            if not issue.get('rules'):
                continue
            refs = dict.fromkeys(s[address] for s in issue['sources'])
            check = ' · '.join([action, ', '.join(issue[field]), *refs])
            for rule in issue['rules']:
                key = gap_key(issue, rule)
                index.setdefault(key, [tr('Применимость спорна', 'Applicability disputed')]).append(check)
    return {key: ' · '.join(parts) for key, parts in index.items()}


def profile_details(row, tr):
    """Keep the subject window and each mapped entry's source separate."""
    profile = row.get('profile', {})
    for item in [profile, *profile.get('entries', [])]:
        prefix = ''
        if item is not profile:
            prefix = item['key'] + ' · '
            yield prefix + ' · '.join(filter(None, (item.get('component'), item.get('operation'), item.get('source'))))
        if item.get('eventSource'):
            window = tr('Полное окно', 'Complete window') if item.get('complete') else tr('Неполное окно', 'Partial window')
            yield prefix + ' · '.join([window, item['eventSource'], *item.get('events', [])])


def path_lines(report, tr):
    """One example of unattempted work per mapped path, without scoring coverage."""
    disputes = gap_disputes(report, tr)
    pending = {}
    for gap in report.get('unattempted', []):
        for key in gap.get('paths', []):
            pending.setdefault(key, gap)
    for path in report.get('pathCoverage', []):
        title = ' · '.join((path['key'], path['component'], path['operation']))
        if path.get('label') and path['label'] != path['operation']:
            title += ' · ' + path['label']
        details = [tr('Правил с попыткой ', 'Rules attempted ') + str(path['checked']),
                   tr('С PASS или FAIL ', 'With PASS or FAIL ') + str(path['decided']),
                   tr('Пары MUST/SHOULD без PASS или FAIL ', 'MUST/SHOULD pairs without PASS or FAIL ') + str(path['gaps'])]
        gap = pending.get(path['key'])
        if gap:
            details.append(tr('Без попытки', 'Not attempted') + ' · ' + gap['id'] + ' · ' + gap['target'])
            if disputes and gap_key(gap) in disputes:
                details.append(tr('Применимость спорна', 'Applicability disputed'))
        yield title, ' · '.join(details)


def investigations(report):
    """Only recover reported effects. Never copy a withheld remedy or infer a finding."""
    from program import cause_ref, legacy_cause_ref
    index = report.get('causeIndex', {})
    if not index:
        return []
    require(report.get('causeDigest') == fingerprint(index), 'Changed cause index. Export again')
    reference = cause_ref if 'causeRefVersion' in report else legacy_cause_ref
    checks = {r.get('key'): r for r in report['checks']}
    result = []
    for key, claim in index.items():
        row = checks.get(key)
        if not row or row.get('category') != 'question':
            continue
        require(claim['ref'] == reference(report, row, claim), 'Changed observation')
        peer = checks.get(row.get('heldBy'))
        review = row.get('independentReview', row)
        supported = (review.get('decision') == 'confirmed' or
                     review.get('quality', {}).get('supported') is True)
        steps = [row['nextCheck']]
        if peer:
            steps.append(f"{peer['key']} · {peer['source']}")
            if peer.get('nextCheck') and peer['nextCheck'] not in steps[0]:
                steps.append(peer['nextCheck'])
            steps.append('Сопоставьте условия обеих проверок и перепроверьте спорный эффект независимо.')
        elif not supported:
            steps.append('Приведите источник условия, наблюдаемый результат и контрольный случай. '
                         'Запросите независимую сверку.')
        result.append(dict(key=key, ref=claim['ref'], id=row['id'], target=row['target'],
                           source=row['source'], cause=claim['cause'], consequence=claim['consequence'],
                           review=review.get('decision') or 'unchecked', heldBy=row.get('heldBy'),
                           purpose='investigate' if supported else 'evidence',
                           nextCheck=' · '.join(steps), readyForHandoff=False))
        priority = report.get('reviewedPriorities', {}).get(key)
        if (peer and row.get('decision') == 'confirmed' and row.get('quality', {}).get('priority') is True
                and priority in ('P0','P1','P2','P3')):
            result[-1]['reviewedPriority'] = priority
    return sorted(result, key=lambda item: (item['purpose'] != 'investigate', item.get('reviewedPriority', 'Z')))


def question_links(reviews, questions):
    """Evidence indices were selected by the gate. Never match by wording or infer a merge."""
    links = {}
    for group in reviews:
        for n in group['questions']:
            link = links.setdefault(n, dict(question=n, status=questions[n]['status'], via=[], reviewRefs=[]))
            link['reviewRefs'].append(group['ref'])
            if group['kind'] not in link['via']:
                link['via'].append(group['kind'])
            if isinstance(questions[n].get('key'), str):
                link['key'] = questions[n]['key']
    return list(links.values())


def held_effects(board):
    """Project reviewed FAIL evidence only after handoff and planning inputs are final."""
    groups = {g['ref']: g for g in board['handoffReviews']}
    items = {item['key']: item for item in board['items']}
    order = ('check', 'mapped', 'entry', 'location', 'root', 'work', 'legacy')
    for key, item in items.items():
        if item['readyForHandoff']:
            continue
        reviews = sorted((groups[ref] for ref in item['reviewRefs']),
                         key=lambda g: order.index(g['kind']))
        # The same original backlog key already binds the same input and effect.
        # A shared question, merge suggestion or root alone never proves equivalence.
        effects = {}
        for n, row in enumerate(item['evidence']):
            if (row.get('category') in ('risk', 'defect') and row.get('status') == 'FAIL'
                    and row.get('decision') == 'confirmed' and row.get('challenge')):
                effects.setdefault(row['backlogKey'], []).append(n)
        for indices in effects.values():
            rows = [item['evidence'][n] for n in indices]
            row = min(rows, key=lambda r: r['priority'])
            relevant = [g for g in reviews if any(
                m['key'] == key and set(indices).intersection(m['evidence']) for m in g['members'])]
            peers = sorted({m['key'] for g in relevant for m in g['members'] if m['key'] != key})
            links = question_links(relevant, board['questions'])
            question = links[0]['question'] if links else None
            if question is not None:
                first = board['questions'][question]['nextCheck']
            elif any(g['kind'] in ('root', 'work') for g in relevant):
                first = 'Сравните проявления на одном контрольном примере. Сохраняется ли одно без другого?'
            elif reviews and not relevant:
                first = 'Сверьте блокировку всей карточки. К этому свидетельству отдельный вопрос не привязан.'
            else:
                first = item['nextChecks'][0]
            yield dict(key=row.get('key') or key, itemKey=key, evidence=indices,
                       id=row['id'], target=row['target'], source=row['source'],
                       category=row['category'], status=row['status'], purpose='investigate',
                       cause=row['cause'], consequence=row['consequence'], review=row['decision'],
                       reviewedPriority=row['priority'], readyForHandoff=False,
                       blockers=list(item['handoffBlockers']), relatedItems=peers,
                       firstQuestion=question, questionLinks=links, nextCheck=first)


def investigation_queue(report, board):
    effects = investigations(report) + list(held_effects(board))

    def position(effect):
        # Only a display order. Keep potential peers adjacent within a priority.
        key = effect.get('itemKey', effect['key'])
        return (effect['purpose'] != 'investigate', effect.get('reviewedPriority', 'Z'),
                min([key, *effect.get('relatedItems', [])]), key)
    return sorted(effects, key=position)


def conflicts(report, previous=None):
    """A historic fingerprint alone cannot identify today's entry or authorize a transfer."""
    current = set(report.get('ambiguousEntries', []))
    groups = {g['fingerprint']:g for g in report.get('entryConflicts', [])}
    prior = set((previous or {}).get('history', {}).get('ambiguousEntries', []))
    old = {g['fingerprint']:g for g in (previous or {}).get('entryConflicts', [])}
    for key in sorted(current | prior):
        group = dict(groups.get(key, {}) if key in current else old.get(key, {}))
        if key not in current and group:
            group.setdefault('lastSeen', previous['revision'])
        yield dict(group, fingerprint=key, current=key in current, historical=key in prior)


def conflict_lines(groups, tr):
    for group in groups:
        status = tr('Текущая карта','Current map') if group['current'] else ''
        if group['historical']:
            status += (' + ' if status else '') + tr('История','History')
        parts = [status, group['fingerprint']]
        if group.get('lastSeen'):
            parts.append(tr('Прошлая карта','Prior map') + ' · ' + group['lastSeen'])
        for key, label in [('active',tr('Входы','Active')), ('excluded',tr('Исключены','Excluded'))]:
            if group.get(key):
                parts.append(label + ' ' + ', '.join(e['id']+' @ '+e['source'] for e in group[key]))
        if group.get('address'):
            a = group['address']
            parts.extend([a['component'], a['operation'], a['label']])
        yield ' · '.join(parts)
    if groups:
        from continuity import MAP_RECHECK
        yield tr('Совпадают метка и файл. Для активных входов совпадают также компонент и операция. '
                 + MAP_RECHECK,
                 'Labels and files match. Active peers also share a component and operation. Line numbers '
                 'alone cannot distinguish portable identities. Check exclusions and registrations. '
                 'Keep handoff on hold. If distinct operations are proven, review a separate map '
                 'and recheck continuity without carrying approval forward.')


def effect_line(effect):
    if 'itemKey' in effect:
        return ' · '.join([effect['reviewedPriority'], effect['key'], effect['category'],
                           effect['consequence'], 'Передача приостановлена', *effect['blockers'],
                           'Первый шаг', effect['nextCheck'], effect['itemKey']])
    purpose = 'Проверить связь' if effect['purpose'] == 'investigate' else 'Недостаточно свидетельств'
    if 'reviewedPriority' in effect:
        purpose += ' · ' + effect['reviewedPriority']
    return (f"{purpose} · {effect['key']} · {effect['id']} · {effect['target']} · {effect['source']} · "
            f"{effect['cause']} → {effect['consequence']} · {effect['review']} · {effect['nextCheck']}")


def overview(board, tr):
    items = board['items']
    ready = [i for i in items if i['readyForHandoff']]
    held = [i for i in items if not i['readyForHandoff']]
    priorities = Counter(i['priority'] for i in held if i.get('priority'))
    yield tr('Принято владельцем и допущено','Accepted and cleared'), str(sum(i['lane']=='accepted' for i in ready))
    yield tr('Готово к обсуждению','Ready to discuss'), str(sum(i['lane']=='proposed' for i in ready))
    yield tr('Карточки с блокировками','Blocked cards'), ' · '.join(
        [str(len(held))] + [f'{p} × {n}' for p,n in sorted(priorities.items())])
    yield tr('Открытые вопросы','Open questions'), str(len(board['questions']))


def prior_approval(item):
    return item['lane'] == 'review' and (item['decision'] or {}).get('status') == 'accepted'


def approval_note(item, tr):
    if prior_approval(item):
        return tr('Нужно повторное согласование', 'Owner approval needs renewal')
    if item['lane'] == 'accepted':
        return tr('Принято владельцем', 'Accepted by owner')


def decision_counts(items, tr):
    """Use the final lane for current consent and the stored decision for history."""
    ready = sum(i['readyForHandoff'] for i in items)
    accepted = [i for i in items if i['lane'] == 'accepted']
    prior = sum(prior_approval(i) for i in items)
    yield tr('Ключи с техническим допуском', 'Keys cleared for handoff'), str(ready)
    yield tr('Удержанные ключи', 'Blocked keys'), str(len(items) - ready)
    yield tr('Действующее согласие владельца', 'Current owner approvals'), str(len(accepted))
    yield tr('Приняты владельцем и допущены', 'Accepted by owner and cleared'), str(
        sum(i['readyForHandoff'] for i in accepted))
    if prior or accepted:
        yield tr('Прежнее согласие на пересмотре', 'Prior approvals under review'), str(prior)


def decision_summary(data, tr):
    """Use the final board only. Evidence may cite the same card many times."""
    report = data['program']
    counts = [tr('Наблюдения', 'Observations') + ' ' + str(len(report['checks'])),
              tr('Отдельные предложения', 'Standalone proposals') + ' ' + str(len(data['tasks']))]
    board = data.get('backlog')
    if board is not None:
        items = board['items']
        counts.append(tr('Карточки бэклога', 'Backlog cards') + ' ' + str(len(items)))
        if items:
            counts.extend(label + ' ' + count for label, count in decision_counts(items, tr))
    scenarios = report.get('scenarioCoverage')
    if scenarios and 'total' in scenarios and 'open' in scenarios:
        counts.append(tr('Открыто вопросов по сценариям', 'Open scenario questions')
                      + f" {scenarios['open']} / {scenarios['total']}")
        counts.append(tr('PASS и FAIL связанных проверок не доказывают исход каждой ветви.',
                         'Linked PASS and FAIL results do not establish each branch outcome.'))
    yield tr('Сводка', 'Summary'), ' · '.join(counts)
    if board is None:
        return
    # Show examples in board order. "first" is author prose without a card reference.
    groups = {True: [], False: []}
    for item in items:
        groups[item['readyForHandoff']].append(item)
    holds = {}
    for effect in board.get('investigations', []):
        if 'itemKey' in effect:
            holds.setdefault(effect['itemKey'], effect)
    for cleared, cards in groups.items():
        if not cards:
            continue
        title = tr('Допуск', 'Cleared') if cleared else tr('Удержание', 'Hold')
        for item in cards[:2]:
            name = item['title']
            lane = approval_note(item, tr) or item['lane']
            parts = [title, lane, name if len(name)<=120 else name[:119]+'…',
                     tr('Свидетельств', 'Evidence records') + ' ' + str(len(item['evidence']))]
            if not cleared:
                parts.append(next(hold_labels(item['handoffBlockers'], tr),
                                  tr('Сверьте карточку', 'Review the card')))
                effect = holds.get(item['key'])
                if effect and effect.get('firstQuestion') is not None:
                    q = board['questions'][effect['firstQuestion']]
                    parts.append(effect['key'] + ' ↔ ' + (q.get('key') or q['id']) + ' · ' + q['source'])
                elif effect and effect.get('relatedItems'):
                    parts.append(tr('Сверьте механизм и приёмку всей группы.',
                                    'Compare the mechanism and acceptance across the group.'))
            yield item['key'], ' · '.join(parts)
        if len(cards) > 2:
            yield title, tr('Ещё ключей в задачах', 'More keys under Tasks') + ' · ' + str(len(cards)-2)


def proposal_counts(data, tr):
    yield tr('Предложения из заметок', 'Proposals from notes'), str(len(data['tasks']))
    if 'backlog' in data:
        items = data['backlog']['items']
        yield tr('Карточки бэклога', 'Backlog cards'), str(len(items))
        if items:
            yield from decision_counts(items, tr)


def hold_labels(blockers, tr):
    """Translate standard explanations for display only. Preserve project wording."""
    english = {
        'Остались вопросы по проверке или первопричине': 'Open questions about the check or potential cause',
        'Проверьте ссылки сценария и связанных проверок': 'Verify scenario and check citations',
        'Сверить другие карточки с этой первопричиной': 'Compare cards with the same reported root cause',
        'Не все ключи для объединения найдены': 'Missing original merge keys',
        'Уточните входы и состав проверок гарантии': 'Confirm inputs and checks for the guarantee',
        'Нет полной независимой проверки качества': 'Incomplete independent review',
        'Завершите сверку причин': 'Finish matching causes',
        'Сверьте повторы одного эффекта и согласуйте общую правку и приёмку':
            'Compare repeated effects and agree on the change and acceptance checks',
        'Совпадает правка. Сверьте все условия приёмки': 'Same proposed fix. Compare acceptance checks',
    }
    for reason in blockers:
        start, sep, tail = reason.partition(' · ')
        yield tr(reason, english.get(start, start) + sep + tail)


def question_details(row, kinds, claim, by_key, risk, tr, matches=()):
    reasons = {
        'check': tr('Совпали правило, область и объект', 'Same rule, scope and target'),
        'mapped': tr('Один вход на карте и правило', 'Same mapped input and rule'),
        'entry': tr('Общий вход контракта', 'Shared contract entry'),
        'location': tr('Ссылка на свидетельство проверки', 'Reference to check evidence'),
        'root': tr('Одна группа проверки причин', 'Same cause review group'),
        'work': tr('Совпадение предлагаемой работы', 'Matching proposed work'),
        'legacy': tr('Совпадение по прежней привязке', 'Legacy binding match'),
        'heldBy': tr('Прямая блокировка в экспорте', 'Explicit hold in export'),
    }
    review = row.get('independentReview', {})
    require(isinstance(review, dict), 'Malformed question review')
    identity = [row.get('key'), row['id'], row['target'], row['status'],
                review.get('decision') or row.get('decision'), row['source']]
    yield tr('Связанный вопрос','Related question'), ' · '.join(v for v in identity if isinstance(v,str) and v)
    if claim:
        yield tr('Проверяемая версия','Claim under review'), claim['cause'] + ' → ' + claim['consequence']
    if isinstance(row.get('aspect'), str):
        yield tr('Аспект','Aspect'), row['aspect']
    if isinstance(row.get('reportedStatus'), str):
        yield tr('Исходный ответ','Originally reported'), row['reportedStatus']
        for key in array(row.get('relatedChecks', [])):
            other = by_key.get(key) if isinstance(key, str) else None
            if other and isinstance(other.get('reportedStatus'), str):
                yield tr('Другое свидетельство','Other evidence'), ' · '.join(
                    [key, other['source'], other['reportedStatus'], tr('сейчас','now'), other['status']])
    source = review.get('source') or row.get('verification')
    if isinstance(source, str) and source and source not in (row['source'], row['nextCheck']):
        yield tr('Сверка вопроса','Question review'), source
    control = review.get('counterexample') or row.get('counterexample')
    if isinstance(control, str) and control:
        yield tr('Контрпример','Counterexample'), control
    basis = [reasons[k] for k in kinds]
    for match in matches:
        # Display only the gate's own input. The question may cover other operations.
        fields = [match.get(k) for k in ('component', 'operation', 'label', 'source')]
        name = ' · '.join(dict.fromkeys(v for v in fields if isinstance(v, str) and v))
        if name and name not in basis:
            basis.append(name)
    yield tr('Основание связи','Link basis'), ' · '.join(basis)
    yield tr('Запрос проверки','Requested check'), row['nextCheck']
    if 'location' in kinds:
        check = tr('Подтверждает ли эта ссылка условие проверки в той же ревизии?',
                   'Does this citation support the condition in the same revision?')
    else:
        check = tr('При том же входе возможен ли эффект без условия из вопроса? '
                   'Сверьте механизмы независимо до объединения.',
                   'On the same input, can the effect occur without the condition in the question? '
                   'Check the mechanisms independently before grouping.')
    peer = row.get('key') if isinstance(row.get('key'), str) else row['id']
    yield tr('Проверка связи','Link check'), f"{risk} ↔ {peer} · {check}"


def traces(effects, board, tr):
    """Join once for the reading views. Keep long questions in one place in JSON."""
    questions = board.get('questions', [])
    counts = Counter(q['key'] for q in questions if isinstance(q.get('key'), str))
    by_key = {q['key']:q for q in questions if isinstance(q.get('key'), str) and counts[q['key']] == 1}
    claims = {e['key']:e for e in effects if 'itemKey' not in e}
    items = {i['key']:i for i in board.get('items', [])}
    reviews = {g['ref']:g for g in board.get('handoffReviews', [])}
    for effect in effects:
        item = items.get(effect.get('itemKey'))
        links = []
        facts = [(tr('Наблюдение','Observation'), ' · '.join(filter(None, [
            effect['target'], effect['source'], effect.get('status'), effect['review'], effect['cause']])))]
        if item:
            for n in effect['evidence']:
                row = item['evidence'][n]
                fields = [row['verification']]
                if row['source'] != effect['source']:
                    fields.insert(0, row['source'])
                facts.append((tr('Независимая сверка','Independent review'), ' · '.join(fields)))
                facts.append((tr('Контрпример к риску','Risk counterexample'), row['counterexample']))
            for link in effect.get('questionLinks', []):
                question = questions[link['question']]
                claim = claims.get(link['key']) if link.get('key') in by_key else None
                # Older boards can lack handoffReviews. Never guess the input.
                matches = (reviews[ref]['match'] for ref in link.get('reviewRefs', []) if ref in reviews)
                links.append(list(question_details(question, link['via'], claim, by_key, effect['key'], tr, matches)))
        else:
            peer = by_key.get(effect.get('heldBy'))
            if peer and peer.get('category') == 'question':
                links.append(list(question_details(peer, ['heldBy'], claims.get(peer['key']), by_key, effect['key'], tr)))
        if links:
            facts.append((tr('Проверка риска','Risk check'), effect['key'] + ' · ' + tr(
                'Сопоставьте исходный вход с контрольным без указанного условия. В каком случае воспроизводится последствие?',
                'Compare the original input with a control lacking the reported condition. Which reproduces the effect?')))
        else:
            step = effect['nextCheck']
            if item and effect['relatedItems']:
                step = tr(step, 'Compare both effects on one control input. Can one occur without the other?')
            elif item and item.get('reviewRefs') and effect.get('questionLinks') == []:
                step = tr(step, 'Review the hold on the whole card. No separate question is linked to this evidence.')
            facts.insert(1, (tr('Первый шаг','First step'), step))
        yield effect, facts, links


def investigation_rows(effects, board, tr):
    for effect, facts, links in traces(effects, board, tr):
        label = ' · '.join(filter(None, [effect.get('reviewedPriority'),effect['key'],effect['id']]))
        yield tr('Последствие','Consequence'), label + ' · ' + effect['consequence']
        if 'itemKey' in effect:
            yield tr('Передача приостановлена','Handoff blocked'), ' · '.join(
                [effect['itemKey'], *hold_labels(effect['blockers'], tr)])
        yield facts[0]
        if links:
            yield from links[0]
        yield from facts[1:]
        for link in links[1:]:
            yield from link


def investigation_html(effects, board, tr):
    from html import escape as esc
    items = board.get('items', [])
    if not effects:
        return ''
    index = {item['key']: n for n, item in enumerate(items)}
    labels = {}
    for effect in effects:
        if 'itemKey' in effect:
            labels.setdefault(effect['itemKey'], []).append(effect['key'])
    title = tr('Расследовать до передачи', 'Investigate before handoff')
    hint = tr('Заблокированные карточки и открытые вопросы. Первый шаг не снимает остальные ограничения.',
              'Blocked cards and open questions. The first step does not clear other holds.')
    body = [f'<section id="investigations"><h2>{title} <small>{len(effects)}</small></h2>',
            f'<p class="muted">{hint}</p>']
    def fields(pairs):
        return ''.join('<p><b>' + esc(k) + '</b> · ' + esc(v) + '</p>' for k,v in pairs)

    for pos, (effect, facts, questions) in enumerate(traces(effects, board, tr)):
        label = ' · '.join(filter(None, [effect.get('reviewedPriority'), effect['key'], effect['id']]))
        expanded = ' open' if len(effects) <= 5 or pos < 2 else ''
        if 'itemKey' in effect:
            status = effect['category'] + ' · ' + tr('Передача заблокирована', 'Handoff blocked')
        else:
            status = (tr('Проверить связь','Investigate the link') if effect['purpose']=='investigate'
                      else tr('Недостаточно свидетельств','Insufficient evidence'))
        body.append(f'<details class="record" id="case-{pos}"{expanded}><summary><b>' + esc(label) + '</b> · ' +
                    esc(status) + '<br>' + esc(effect['consequence']) + '</summary>')
        if 'itemKey' in effect:
            n = index[effect['itemKey']]
            item = items[n]
            body.append('<p>' + esc(' · '.join(hold_labels(effect['blockers'], tr))) + '</p>')
            peers = effect['relatedItems']
            if peers:
                links = ', '.join(f'<a href="#card-{index[k]}">{esc(", ".join(labels.get(k, [k])))}</a>'
                                  for k in peers[:3])
                if len(peers) > 3:
                    links += ' +' + str(len(peers)-3)
                body.append('<p>' + tr('Возможная связь, отдельно', 'Possible link, kept separate') + ' · ' + links + '</p>')
        body.append(fields(facts[:1]))
        if questions:
            body.append(fields(questions[0]))
            if len(questions) > 1:
                body.append('<details><summary>' + tr('Другие вопросы','Other questions') +
                            f' ({len(questions)-1})</summary>')
                body.extend('<div>' + fields(q) + '</div>' for q in questions[1:])
                body.append('</details>')
        body.append(fields(facts[1:]))
        if 'itemKey' in effect:
            body.append(f'<a href="#card-{n}">' + tr('Карточка и все проверки','Card and all checks') +
                        f' ({len(item["nextChecks"])})</a>')
        body.append('</details>')
    return ''.join(body) + '</section>'


def remaining_lines(report, tr):
    """Separate disagreement about a path stage from check and profile conflicts."""
    if report.get('unattempted') and report.get('mode') != 'quick':
        gap = report['unattempted'][0]
        parts = [gap['scope'], gap['target'], *gap['paths'], gap['id']]
        dispute = gap_disputes(report, tr).get(gap_key(gap))
        if dispute:
            parts.append(dispute)
            if gap.get('obligation'):
                parts.append(tr('Уточните, действует ли обещание', 'Check whether the promise applies')
                             + ' · ' + gap['obligation']['source'])
        else:
            requirement = next((r.get('requirement') for r in report.get('rules', []) if r['id'] == gap['id']), None)
            hint = 'explain ' + gap['id']
            parts.extend([practice_level(gap, tr), tr(requirement or hint, hint),
                          tr('Сверьте с источником для этого объекта или укажите границу доступа.',
                             'Check the source for this object or state the access limit.')])
        yield tr('Без попытки · пример', 'Not attempted · example'), ' · '.join(parts)
    unavailable = report.get('unavailable', [])
    if unavailable:
        yield tr('Недоступные задания', 'Unavailable jobs'), str(len(unavailable)) + ' · ' + tr(
            'Устраните причину недоступности до повтора. Для независимой сверки нужны разрешение и другой исполнитель.',
            'Resolve the access constraint before retrying. Independent review requires permission and another reviewer.')
    if report.get('missingVerdicts'):
        yield tr('Утверждения без вердикта', 'Claims awaiting a verdict'), str(len(report['missingVerdicts']))
    depth = report.get('depthCoverage')
    if depth:
        paths = depth['paths']
        for field, label, hint in (
            ('conflicts', tr('Спор об этапе пути', 'Disputed path stage'),
             tr('Повтор не отменяет разногласие. Сверьте обе позиции и условие исключения.',
                'A retry cannot erase a disagreement. Compare both accounts and the exclusion condition.')),
            ('missing', tr('Нет свидетельства об этапе', 'Missing stage evidence'),
             tr('Проверьте этап по исходникам и укажите место или основание исключения.',
                'Trace the stage in the source and cite the location or the basis for exclusion.'))):
            pairs = [(key, step) for key, path in paths.items() for step in path[field]]
            if pairs:
                key, step = pairs[0]
                observations = paths[key]['observations'].get(step, [])
                refs = [tr('Задание ', 'Job ') + str(o['job']) + ' ' + o.get('at', '') for o in observations[:3]]
                yield label + ' · ' + str(len(pairs)), ' · '.join([
                    key, step, *refs, hint, 'depthCoverage.paths → observations'])
    # A decided rule can still have a partial observation in the very same cell.
    if 'expected' in report:
        rows = {row['key']:row for row in report['checks']}
        for obj in report['expected']['objects']:
            for cell in obj['checks'].values():
                refs = [rows[k] for k in cell.get('refs', []) if k in rows]
                if not any(r['status'] in ('PASS', 'FAIL') for r in refs):
                    continue
                other = next((r for r in refs if r['status'] in ('UNKNOWN', 'PARTIAL')), None)
                if other:
                    yield tr('Смешанные результаты', 'Mixed results'), ' · '.join([
                        other['id'], ', '.join(r['key'] + ' ' + r['status'] for r in refs),
                        other['source'], other.get('nextCheck', ''), tr(
                            'Неполное наблюдение может не входить в gaps.',
                            'A partial observation may fall outside gaps.')])
                    return


def progress_lines(report, tr, causes=()):
    """A report is a snapshot. Only the original session can issue or accept work."""
    info, progress = report['continuation'], report['nextReview']
    require(isinstance(info, dict) and isinstance(progress, dict), 'Invalid program progress')
    status = progress.get('status')
    reasons = {
        'paused': tr('Явная пауза. После согласования возобновите тот же сеанс.',
                     'Explicit pause. Resume the same session when authorized.'),
        'waiting': tr('Текущая волна открыта. Можно принимать ответы по отдельности.',
                      'The current wave is open. Replies can be accepted individually.'),
        'unavailable': tr('Есть недоступные задания. Повторите после восстановления доступа.',
                          'Some assignments were unavailable. Retry once access returns.'),
        'budgetExhausted': tr('Лимит назначений исчерпан. Расширение требует согласования и само по себе не даёт доказательств.',
                              'Assignment limit reached. An increase needs approval and supplies no evidence by itself.'),
        'noEligibleWork': tr('Нет доступного повтора в этом сеансе. Сверьте открытые вопросы по новым источникам.',
                             'No eligible retry in this session. Check open questions against new evidence.'),
        'eligible': tr('Есть доступные проверки. Сверьте текущую контрольную точку.',
                       'Checks are available. Inspect the latest checkpoint.'),
        'manual': tr('Доступен ручной проход по открытым проверкам.', 'Open checks allow a manual pass.'),
        'noProgress': tr('Проверки повторились. Сначала получите новые свидетельства.',
                         'The same gaps recurred. Obtain new evidence before another pass.'),
        'passLimit': tr('Достигнут предел дополнительных проходов. Сверьте остаток вручную.',
                        'Recovery pass limit reached. Review remaining gaps manually.'),
        'covered': tr('Программа выполнена в заданных границах.', 'Program complete within scope.'),
    }
    reason = info.get('stopReason')
    require(isinstance(reason,str) and reason in reasons, 'Invalid stop reason')
    state = [report['phase'], reasons[reason]]
    if status == 'stopped' and report['completion'] != 'COMPLETE':
        state.insert(0, tr('Очередь исчерпана с пробелами', 'Queue exhausted with gaps'))
    if reason == 'noEligibleWork' and info.get('remaining') == 0:
        state.append(tr('Лимит также исчерпан. Увеличение не добавит заданий.',
                        'The budget is also exhausted. Increasing it adds no jobs.'))
    if status == 'waiting':
        state.append(tr('Выданы', 'Issued') + ' · ' + ', '.join(map(str, array(progress.get('outstanding')))))
    if report['queued']:
        state.append(tr('В очереди', 'Queued') + ' · ' + str(report['queued']))
    yield tr('Ход программы','Program progress'), ' · '.join(state)
    yield from remaining_lines(report, tr)
    if info.get('passLimit') is not None:
        yield tr('Дополнительные проходы','Recovery passes'), f"{info['passes']} / {info['passLimit']}"
    if 'mapBudget' in info['missingPrerequisites']:
        yield tr('Ограничение','Constraint'), tr('Достигнут потолок карты.', 'Map budget reached.')
    if 'repoAtStart' in info['missingPrerequisites']:
        yield tr('Глубина','Depth'), tr('Сеанс начат без --repo. Для проверки глубины нужен отдельный запуск со снимком.',
                                      'Started without --repo. Depth recovery needs a separate run with a snapshot.')
    if 'confirmedFlows' in info['missingPrerequisites']:
        yield tr('Сценарии','Scenarios'), tr('Нет подтверждённой карты сценариев.', 'No confirmed scenario map.')
    commands = {'program --resume','program --extend 1','program --retry-unavailable',
                'program --revisit-depth','program --revisit-scenarios'}
    for cmd in array(info.get('commands')):
        require(isinstance(cmd, str) and cmd in commands, 'Invalid continuation command')
        yield tr('Вариант для исходного сеанса','Option for original session'), cmd

    checks = {row['key']:row for row in report['checks']}
    pending = array(progress.get('priorityChecks'))
    proposals = {c['key']:c['proposal'] for c in causes if c.get('proposal')}
    # Only an explicit T → F reference can bring a later check into the short view.
    selected = [c for c in pending if c['key'] in proposals][:3]
    selected.extend([c for c in pending if c['key'] not in proposals][:3-len(selected)])
    shown = set()
    for choice in selected:
        row = checks[choice['check']]
        labels = [choice['priority'], choice['key']]
        if choice['key'] in proposals:
            labels[1] = proposals[choice['key']] + ' → ' + choice['key']
        if choice['proposed']:
            labels.append(tr('заявленный приоритет','proposed priority'))
        if choice['key'] != choice['check']:
            labels.append(tr('зависит от','held by') + ' ' + choice['check'])
        labels.extend([row['id'],row['target'],row['source']])
        claim = report['causeIndex'].get(choice['check'])
        if claim:
            labels.append(claim['cause'] + ' → ' + claim['consequence'])
        number = choice['assignment']
        if choice['status'] == 'issued' and status == 'waiting':
            require(type(number) is int and number in progress['outstanding'], 'Invalid assignment number')
            if number in shown:
                labels.append(tr('В том же пакете','In the same batch') + ' ' + str(number))
            else:
                shown.add(number)
                labels.append(tr('Независимо проверьте весь пакет','Independently review the entire batch') +
                              f' · program --assignment {number} --revision SHA --expect-map MAP' +
                              (' --project PROJECT' if report.get('projectId') is not None else ''))
        elif choice['status'] == 'issued':
            labels.append(tr('Задание сохранено на паузе', 'Assignment retained on pause'))
        elif choice['status'] == 'unavailable':
            labels.append(tr('Недоступно задание','Unavailable assignment') + ' ' + str(choice['unavailable']))
        elif choice['status'] == 'evidence':
            review = row.get('independentReview', row)
            labels.append(review.get('decision') or row['status'])
            if review.get('counterexample'):
                labels.append(review['counterexample'])
            labels.append(tr('Сверьте основания вопроса. Новое задание не выдано.',
                             'Inspect the evidence behind the question. No new assignment issued.'))
        elif report['mode']=='exhaustive' and report['phase']=='search' and status=='waiting':
            labels.append(tr('Сверка ещё не выдана. Завершите поиск. При наличии бюджета проверьте фазу interim.',
                             'Review not issued yet. Finish the search. Check the interim phase if budget remains.'))
        else:
            labels.append(tr('Сверка ещё не выдана. Не пропускайте очередь.',
                             'Review not issued yet. Preserve the queue.'))
        title = (tr('Сверка предложения', 'Proposal review') if choice['key'] in proposals else
                 tr('Очередь важных сверок', 'Priority review queue'))
        yield title, ' · '.join(labels)
    if len(pending)>3:
        yield tr('Другие сверки','More checks'), f'{len(pending)-3} · nextReview.priorityChecks'
    uncertain = sum(row['status'] in ('UNKNOWN','PARTIAL') for row in report['checks'])
    if uncertain:
        yield tr('Наблюдения UNKNOWN или PARTIAL','UNKNOWN or PARTIAL observations'), str(uncertain) + ' · ' + tr(
            'Ответы могут пересекаться с ожидающими сверки. Повтор требует основания.',
            'These can overlap pending reviews. A repeat needs a reason.')
    paths = array(progress.get('criticalPaths'))
    if paths:
        details = []
        for path in paths[:5]:
            line = f"{path['path']} · {path['completed']}/2"
            if path['assignments']:
                line += ' · ' + tr('задания','jobs') + ' ' + ', '.join(map(str,path['assignments']))
            details.append(line)
        if len(paths)>5:
            details.append(f"+{len(paths)-5} · nextReview.criticalPaths")
        yield tr('Критические пути · независимые разборы','Critical paths · independent analyses'), ' / '.join(details)
