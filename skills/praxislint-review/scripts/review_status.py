"""Read-only explanations of the existing coverage and handoff decisions."""
from collections import Counter

from assessment import require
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
    yield tr('Пробелы MUST и SHOULD','MUST and SHOULD gaps'), str(summary['requiredGaps'])
    if summary['unattemptedRequired'] is not None:
        yield tr('Из них без попытки','Of these, unattempted'), str(summary['unattemptedRequired'])
    if 'objectChecks' in summary:
        for key, ru, en in [('unstarted','Проверки объектов без попытки','Object checks not started'),
                            ('unknownApplicability','Применимость неизвестна','Applicability unknown'),
                            ('inconclusive','Ответ UNKNOWN или PARTIAL','UNKNOWN or PARTIAL results')]:
            yield tr(ru,en), f"{summary[key]} / {summary['objectChecks']}"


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
            question = next((n for g in relevant for n in g['questions']), None)
            if question is not None:
                first = board['questions'][question]['nextCheck']
            elif any(g['kind'] in ('root', 'work') for g in relevant):
                first = 'Сравните проявления на одном контрольном примере. Сохраняется ли одно без другого?'
            else:
                first = item['nextChecks'][0]
            yield dict(key=row.get('key') or key, itemKey=key, evidence=indices,
                       id=row['id'], target=row['target'], source=row['source'],
                       category=row['category'], status=row['status'], purpose='investigate',
                       cause=row['cause'], consequence=row['consequence'], review=row['decision'],
                       reviewedPriority=row['priority'], readyForHandoff=False,
                       blockers=list(item['handoffBlockers']), relatedItems=peers,
                       firstQuestion=question, nextCheck=first)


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


def proposal_counts(data, tr):
    yield tr('Предложения из заметок', 'Proposals from notes'), str(len(data['tasks']))
    if 'backlog' in data:
        items = data['backlog']['items']
        yield tr('Карточки бэклога', 'Backlog cards'), str(len(items))
        yield tr('Из них прошли проверку передачи', 'Of these, cleared for handoff'), str(
            sum(i['readyForHandoff'] for i in items))
        yield tr('Решение владельца «принято»', 'Owner decision to accept'), str(
            sum((i['decision'] or {}).get('status') == 'accepted' for i in items))
        yield tr('Приняты владельцем и допущены', 'Accepted by owner and cleared'), str(
            sum(i['readyForHandoff'] and i['lane'] == 'accepted' for i in items))


def investigation_html(effects, items, tr):
    from html import escape as esc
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
    for pos, effect in enumerate(effects):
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
            body.append('<p>' + esc(' · '.join(effect['blockers'])) + '</p>')
            peers = effect['relatedItems']
            if peers:
                links = ', '.join(f'<a href="#card-{index[k]}">{esc(", ".join(labels.get(k, [k])))}</a>'
                                  for k in peers[:3])
                if len(peers) > 3:
                    links += ' +' + str(len(peers)-3)
                body.append('<p>' + tr('Возможная связь, отдельно', 'Possible link, kept separate') + ' · ' + links + '</p>')
            body.append('<p><b>' + tr('Первый шаг', 'First step') + '</b> · ' + esc(effect['nextCheck']) + '</p>')
            body.append(f'<a href="#card-{n}">' + tr('Карточка и все проверки','Card and all checks') +
                        f' ({len(item["nextChecks"])})</a>')
        else:
            body.append('<p>' + esc(effect['nextCheck']) + '</p>')
        body.append('<details><summary>' + tr('Основание', 'Evidence') + '</summary><p>' +
                    esc(' · '.join([effect['target'], effect['source'], effect['cause'], effect['review']])) +
                    '</p></details></details>')
    return ''.join(body) + '</section>'
