"""Presentation of an already reconciled brief. No decisions are derived from prose."""
from collections import Counter
from html import escape as esc
from pathlib import Path
import re

import backlog
import praxislint as pl
import review_status


EN = dict(ARC='Architecture and boundaries', DOC='Documentation', DEV='Code and configuration',
          TST='Behavior testing', SEC='Security', PRV='Privacy and data governance',
          API='Contracts and integrations', DAT='State and recovery', REL='Reliability',
          PERF='Performance', OBS='Observability and SRE', DEL='Delivery and operations',
          SUP='Dependencies and builds', OPS='Kubernetes and infrastructure',
          UX='User journeys', AI='Models, retrieval and inference', AGT='Agent-assisted development')


def labels(data):
    return (lambda ru, en: en) if data['lang'] == 'en' else (lambda ru, en: ru)


def area_names(data):
    if data['lang'] == 'en':
        return EN
    return {r['id'].split('-')[0]: r['area'] for r in pl.load()[2]}


def md(value):
    # Plain one-line prose is safe after a list marker. Preserve control characters
    # and potentially active GitHub syntax as a single, variable-length code span.
    if (value != value.strip() or re.search(
            r'[\x00-\x1f\x7f`<>\[\]\\*_~|@#$&]|://|\bwww\.|^[-+=!]|^\d+[.)]\s', value, re.I)):
        return backlog.literal(value)
    return value


def program_sources(data, tr):
    by_area = {}
    for row in data.get('program', {}).get('checks', []):
        area = row['id'].split('-')[0]
        if area not in data['areas']:
            continue
        parts = [row['scope'], row['target'], review_status.practice_level(row, tr), row['status'], row['source']]
        entries = row.get('profile', {}).get('entries', [])
        if row.get('profileSource') and not any(e.get('source') == row['profileSource'] for e in entries):
            parts.append(tr('Профиль ', 'Profile ') + row['profileSource'])
        parts.extend(review_status.profile_details(row, tr))
        if row.get('obligation'):
            promise = row['obligation']
            parts.extend([tr('Обязательство ', 'Obligation ') + promise['promise'], promise['source']])
        if row.get('decision'):
            parts.append(tr('Сверка ', 'Review ') + row['decision'])
        if row.get('pendingObligations'):
            parts.append(tr('Прежний результат ', 'Earlier result ') + row['reportedStatus'])
        for key in ('exclusion', 'nextCheck'):
            if row.get(key):
                parts.append(row[key])
        by_area.setdefault(area, []).append((row['key'] + ' · ' + row['id'], ' · '.join(parts)))
    return by_area


def topic_intro(tr):
    return (tr('Темы по запросу', 'Requested topics'),
            tr('Выводы автора по указанным объектам. Они не меняют покрытие программы и допуск к передаче.',
               'Reviewer notes for the listed objects only. Program coverage and handoff decisions are unchanged.'))


def topic_fields(item, tr):
    yield tr('Объект и применимость', 'Scope and applicability'), item['scope']
    yield tr('Основание', 'Reason'), item['reason']
    if 'source' in item:
        yield tr('Источник', 'Source'), item['source']
    if 'action' in item:
        yield tr('Следующий шаг', 'Next step'), item['action']


def topic_html(data, tr):
    if not data.get('topics'):
        return ''
    title, note = topic_intro(tr)
    body = [f'<section id="topics"><h2>{title}</h2><p class="muted">{note}</p>']
    for topic in data['topics']:
        body.append('<div class="record"><h3>' + esc(topic['name']) + '</h3><p>'
                    + esc(topic['scope']) + '</p></div><div class="areas">')
        for item in topic['items']:
            status = esc(item['status'])
            body.append(f'<article data-status="{status}"><h3><code>{status}</code>'
                        + esc(item['name']) + '</h3>' + fields(topic_fields(item, tr)) + '</article>')
        body.append('</div>')
    return ''.join(body) + '</section>'


def markdown(data, sections, appendices):
    tr = labels(data)
    names = area_names(data)
    sources = program_sources(data, tr)
    lines = ['# PraxisLint', '']
    code = {tr('Ревизия', 'Revision'), tr('Источник', 'Source'), tr('Каталог', 'Catalog'),
            tr('Статус', 'Status'), 'source', 'id', 'key', 'lane', 'readyForHandoff'}
    for title, pairs in sections:
        lines.extend(['## ' + md(title), ''])
        for key, value in pairs:
            details = ()
            if title == tr('Направления в выборке', 'Sample by area'):
                details = sources.get(key, ())
                if details and value == 'SKIPPED':
                    value = tr('Заметка автора', 'Reviewer note') + ' · SKIPPED'
                key = names[key] + ' · ' + key
            label = '**' + md(key) + '** · ' if key else ''
            if title == 'TLDR' and key == tr('Повторная приёмка', 'Rechecks'):
                label = f'[{key}](#{key.lower().replace(" ", "-")}) · '
            if title == 'TLDR' and re.fullmatch('B-[0-9a-f]{24}', key):
                label = f'[{key}](#{key.lower()}) · '
            lines.append('- ' + label + (backlog.literal(value) if key in code else md(value)))
            lines.extend('  - ' + md(ref) + ' · ' + md(detail) for ref, detail in details)
        lines.append('')
        if title == tr('Направления в выборке', 'Sample by area') and data.get('topics'):
            heading, note = topic_intro(tr)
            lines.extend(['## ' + heading, '', note, ''])
            for index, topic in enumerate(data['topics'], 1):
                title_prefix = tr('Тема', 'Topic') + f' {index} · '
                lines.extend(['### ' + title_prefix + md(topic['name']), '', '- ' + md(topic['scope'])])
                for item in topic['items']:
                    lines.append('- **' + item['status'] + '** · ' + md(item['name']))
                    lines.extend('  - **' + k + '** · ' + md(v) for k, v in topic_fields(item, tr))
                lines.append('')
    for name, raw in appendices:
        fence = '`' * max(3, 1 + max(map(len, re.findall('`+', raw)), default=0))
        lines.extend(['## ' + name, '', fence + 'json', raw, fence, ''])
    return '\n'.join(lines)


def listing(values):
    return '<ul>' + ''.join(f'<li><p>{esc(v)}</p></li>' for v in values) + '</ul>' if values else '<p>—</p>'


def fields(pairs):
    return '<dl>' + ''.join(f'<div><dt>{esc(k)}</dt><dd><p>{esc(v)}</p></dd></div>'
                             for k, v in pairs) + '</dl>'


def fold(key, title, body):
    # Screen readers get a keyboard-operated checkbox. Print always expands the body.
    return (f'<div class="fold"><input class="control" id="{key}" type="checkbox" '
            f'aria-controls="{key}-body"><label for="{key}">{esc(title)}</label>'
            f'<div id="{key}-body">{body}</div></div>')


def choices(name, options):
    return ''.join(f'<input class="control" type="radio" name="{name}" id="{name}-{esc(key)}"'
                   + (' checked' if i == 0 else '') + f'><label for="{name}-{esc(key)}">{esc(value)}</label>'
                   for i, (key, value) in enumerate(options))


def example_effect(data, tr):
    """Show one cause with its own effect, independent of the author's free-form first step."""
    cards = data.get('backlog', {}).get('items', [])
    if cards:
        card = cards[0]
        row = card['evidence'][0]
        target = 'card-0'
        status = (tr('Допуск к передаче', 'Cleared for handoff') if card['readyForHandoff']
                  else tr('Передача приостановлена', 'Handoff withheld'))
        lane = review_status.approval_note(card, tr) or card['lane']
        label = tr('Пример из бэклога', 'Backlog example') + ' · ' + status + ' · ' + lane
    elif data['tasks']:
        card = row = data['tasks'][0]
        target = 'task-' + card['key']
        label = tr('Пример предложения · Нужна независимая сверка', 'Proposal example · Independent review required')
    elif data['risks']:
        return ('<div class="effect"><b>' + tr('Риск из заметок', 'Risk from notes') + '</b>'
                + '<p>' + esc(data['risks'][0]) + '</p></div>')
    else:
        return ''
    pair = [(tr('Причина','Cause'), row['cause']), (tr('Последствие','Consequence'), row['consequence'])]
    priority = esc(card['priority']) if card['priority'] else ''
    badge = f'<span class="{priority}"><b class="priority">{priority}</b></span>' if priority else ''
    return (f'<div class="effect"><div class="trace"><strong>{badge}{esc(label)}</strong>'
            + f'<code>{esc(row["source"])}</code></div>' + fields(pair)
            + f'<a href="#{esc(target)}">' + tr('Основание и приёмка', 'Evidence and acceptance')
            + ' · ' + esc(card['key']) + ' <span aria-hidden="true">↓</span></a></div>')


def intro(data, tr, sections):
    status = data['completion']
    state = {'SAMPLE': tr('Выборка без подтверждённого покрытия программы', 'Sample without verified program coverage'),
             'PAUSED': tr('Программа приостановлена', 'Program paused'),
             'INCOMPLETE': tr('Осталась незавершённая работа', 'Work remains'),
             'COMPLETE_WITH_GAPS': tr('Завершено с пробелами', 'Completed with gaps'),
             'COMPLETE': tr('Программа выполнена', 'Program complete')}[status]
    target, label = 'roadmap', tr('К плану автора','View the author’s plan')
    defer = tr('Автор предлагает отложить', 'Suggested deferral')
    preview = ''.join(f'<h2>{defer}</h2><p>{esc(value)}</p>' if key == defer
                      else f'<p><b>{key}</b> · {esc(value)}</p>' for key, value in sections['TLDR']
                      if key in (defer, tr('Обоснование', 'Rationale'), tr('Сигнал автора', 'Suggested trigger')))
    if 'program' not in data and data['tasks']:
        target, label = 'tasks', tr('Перейти к задачам','View tasks')
    context = []
    if data['keep']:
        keep = data['keep']
        extra = (fold('more-keep', tr('Ещё ', 'More ') + str(len(keep)-2), listing(keep[2:]))
                 if len(keep) > 2 else '')
        context.append('<div><h2>' + tr('Что сохранить','What to keep') + '</h2>' + listing(keep[:2]) + extra + '</div>')
    if preview:
        context.append('<div class="preview">' + preview + '</div>')
    checks = []
    if data['risks'] or data['gaps']:
        checks.append(('concerns', tr('Риски и проверки','Risks and checks')))
    if 'program' in data:
        checks.append(('coverage', tr('Покрытие','Coverage')))
    if data.get('topics'):
        checks.append(('topics', tr('Выбранные темы','Selected topics')))
    checks.append(('evidence', tr('По направлениям','By practice area')))
    links = ''.join(f'<a href="#{key}">{title}</a>' for key, title in checks)
    decisions = []
    if 'program' in data:
        anchors = {item['key']:i for i,item in enumerate(data.get('backlog',{}).get('items', []))}
        for key, value in sections['TLDR']:
            if key in anchors:
                decisions.append(f'<p><a href="#card-{anchors[key]}">{esc(key)}</a> · {esc(value)}</p>')
            elif key in (tr('Сводка','Summary'),tr('Допуск','Cleared'),tr('Удержание','Hold')):
                decisions.append(f'<p>{esc(key)} · {esc(value)}</p>')
        if data['investigations']:
            decisions.append('<a href="#investigations">' + tr('Что удерживает передачу','Review holds') + ' ↓</a>')
    recheck = tr('Повторная приёмка', 'Rechecks')
    outcome = ''.join(f'<p class="muted"><a href="#rechecks">{recheck}</a> · {esc(value)}</p>'
                      for key, value in sections['TLDR'] if key == recheck)
    # Split only for typography. No textual cues are interpreted as verdicts.
    lead, sep, rest = data['tldr'].partition('. ')
    finding = esc(lead + sep) + ('<span>' + esc(rest) + '</span>' if rest else '')
    return f"""
    <section class="summary" id="summary">
      <div class="strap"><div class="state {status}"><strong>{status}</strong> {state}</div>
        <div class="revision">{tr('Ревизия','Revision')} <code>{esc(data['revision'])}</code></div>
      </div>
      <div class="lede">
        <div><div class="kicker">{tr('Главный вывод','Key finding')}</div><h1>{finding}</h1>
          <p class="muted"><b>{tr('Ограничения','Limitations')}</b> · {esc(data['limits'])}</p>{outcome}</div>
        <aside><div class="kicker">{tr('Первый шаг автора','Suggested first step')}</div>
        <p>{esc(data['first'])}</p>
        <a href="#{target}">{label} <span aria-hidden="true">↓</span></a></aside>
      </div>
      <div class="scope"><p><b>{tr('Границы проверки','Review scope')}</b> · {esc(data['scope'])}</p>
        <nav aria-label="{tr('К проверкам','Review details')}">{links}</nav></div>
{example_effect(data, tr)}
{('<div class="notice">' + ''.join(decisions) + '</div>') if decisions else ''}
{('<div class="context">' + ''.join(context) + '</div>') if context else ''}
    </section>"""


def coverage(data, tr):
    report = data.get('program')
    if not report:
        return ''
    metrics = [('untouched', tr('Пути без попытки','Untouched paths')),
               ('criticalRemaining', tr('Критические пути','Critical paths left')),
               ('waiting', tr('Ожидают ответа','Waiting')),
               ('queued', tr('В очереди','Queued')),
               ('missingVerdicts', tr('Утверждения без вердикта','Claims awaiting a verdict')),
               ('unavailable', tr('Недоступные задания','Unavailable jobs')),
               ('conflicts', tr('Споры о проверках и применимости','Check and applicability conflicts')),
               ('windowConflicts', tr('Конфликты окон','Window conflicts')),
               ('profileConflicts', tr('Конфликты профиля','Profile conflicts')),
               ('unconfirmed', tr('Без подтверждения','Unconfirmed')),
               ('blockers', tr('Виды препятствий','Blocker types'))]
    chips = []
    for key, title in metrics:
        value = report.get(key)
        if value:
            count = len(value) if isinstance(value, list) else value
            chips.append(f'<li>{title} <strong>{esc(str(count))}</strong></li>')
    if report.get('limitedEvidence'):
        chips.append('<li>' + tr('Ограниченные свидетельства','Limited evidence') + '</li>')
    counts = list(review_status.coverage_labels(data['coverageSummary'], tr))
    chips[:0] = [f'<li>{label} <strong>{esc(value)}</strong></li>' for label,value in counts]
    return ('<section class="notice"><h2>' + tr('Состояние программы','Program status') + ' · '
            + esc(report['mode']) + '</h2>' + ('<ul class="counts">' + ''.join(chips) + '</ul>' if chips else '')
            + tr('Счётчики могут пересекаться. Начатый путь не означает полное покрытие. ',
                 'Counts may overlap. A started path is not full coverage. ')
            + '<a href="#coverage">' + tr('К данным покрытия','Coverage details') + ' ↓</a></section>')


def continuation(data, tr, sections):
    title = tr('Продолжение','Continuation')
    if title in sections:
        return '<section class="notice"><h2>' + title + '</h2>' + fields(sections.pop(title)) + '</section>'
    return ''


def decisions(data, tr):
    if 'program' not in data:
        return ''
    body = []
    if 'backlog' in data:
        board = data['backlog']
        body.append('<section class="outcomes"><h2>' + tr('Решения и остаток','Decisions and remaining work')
                    + '</h2><dl>' + ''.join(
                        f'<div><dt>{label}</dt><dd>{esc(value)}</dd></div>'
                        for label,value in review_status.overview(board, tr)) + '</dl></section>')
    if data['entryConflicts']:
        body.append('<section class="notice"><h2>' + tr('Неоднозначные входы','Ambiguous entries')
                    + '</h2>' + listing(list(review_status.conflict_lines(data['entryConflicts'], tr))) + '</section>')
    body.append(review_status.investigation_html(
        data['investigations'], data.get('backlog', {'questions':data['program']['checks']}), tr))
    return ''.join(body)


def tasks(data, tr, sections):
    cards = data['tasks']
    reviewed = data.get('backlog', {}).get('items', [])
    priorities = Counter(task['priority'] for task in [*cards, *reviewed] if task['priority'])
    body = ['<section id="tasks"><div class="section-head"><h2>', tr('Задачи','Tasks'),
            '</h2>']
    if priorities:
        options = [('all', tr('Все','All'))] + [(p, p) for p in sorted(priorities)]
        body.append('<fieldset class="filter"><legend class="sr">' + tr('Приоритет','Priority')
                    + '</legend>' + choices('priority', options) + '</fieldset>')
    body.append('</div>')
    if not cards and not reviewed:
        body.append('<p>' + tr('Предложений нет. Проверьте открытые вопросы.',
                               'No proposals. Check outstanding questions.') + '</p>')
    body.append('<p class="muted">' + ' · '.join(
        esc(k + ' ' + v if k else v) for k,v in sections[tr('Предложения','Proposals')]) + '</p>')
    links = {c['proposal']: c for c in data['causes'] if 'proposal' in c}
    for task in cards:
        key, priority = task['key'], task['priority']
        pairs = sections[key + ' · ' + priority]
        link = links.get(key)
        body.append(f'<article class="task {esc(priority)}" id="task-{esc(key)}"><header>'
                    f'<strong class="priority">{esc(priority)}</strong><code>{esc(key)}</code>'
                    f'<h3>{esc(task["target"])}</h3></header>')
        body.append('<div class="decision"><b>' + tr('Предложение','Proposal') + '</b> · '
                    + tr('Сверка','Review') + ' · ' + (esc(link['review']) if link else tr('требуется','required'))
                    + ' · ' + tr('Нет допуска к передаче','Not cleared for handoff') + '</div>')
        body.append('<div class="task-grid"><div>' + fields([pairs[i] for i in (3, 4, 5)])
                    + '</div><div>' + fields(pairs[6:]) + '</div></div>')
        body.append('<footer><code>' + esc(task['source']) + '</code><p>' + esc(task['basis']) + '</p></footer></article>')
    claims = {c['key']: c for c in data['causes'] if 'backlogKey' in c}
    for i, item in enumerate(reviewed):
        key, priority = item['key'], item['priority'] or '—'
        ready = item['readyForHandoff']
        consent = review_status.approval_note(item, tr)
        if not ready:
            title = tr('Передача приостановлена','Handoff withheld')
            if consent:
                title += ' · ' + consent
        elif item['lane'] == 'accepted':
            title = tr('Принято владельцем и допущено','Accepted and cleared')
        elif item['lane'] == 'proposed':
            title = tr('Допуск к передаче на согласование','Cleared for handoff to the owner for discussion')
        else:
            title = consent or tr('Сверьте решение владельца','Check the owner decision')
        title += ' · ' + esc(item['lane'])
        tone = 'fixed' if ready and item['lane'] == 'accepted' else 'notObserved'
        body.append(f'<article class="task {esc(priority)}" id="card-{i}"><header><strong class="priority">{esc(priority)}</strong>'
                    f'<code>{esc(key)}</code><h3>{esc(item["title"])}</h3></header>'
                    f'<p class="decision {tone}">{title}</p>')
        for row in item['evidence']:
            claim = claims.get(row.get('key'), {})
            record = [(tr('Сверка','Review'), claim.get('review', '—')),
                      (tr('Источник','Source'), row.get('source', '—'))]
            if claim.get('reason'):
                record.append((tr('Обоснование приоритета','Priority rationale'), claim['reason']))
            effect = [(tr('Причина','Cause'), row.get('cause', '—')),
                      (tr('Последствие','Consequence'), row.get('consequence', '—'))]
            fix = [(tr('Изменение','Minimal change'), row.get('fix', '—')),
                   (tr('Приёмка','Acceptance'), row.get('acceptance', '—'))]
            if 'counterexample' in row:
                fix.append((tr('Контроль','Counterexample'), row['counterexample']))
            body.append('<div class="task-grid"><div>' + fields(effect + record) +
                        '</div><div>' + fields(fix) + '</div></div>')
        if item['reviewReasons'] or item['handoffBlockers']:
            steps = item.get('nextChecks', [])
            holds = review_status.hold_labels(item['handoffBlockers'], tr)
            body.append('<footer>' + listing([*item['reviewReasons'], *holds]) +
                        ('<details><summary>' + tr('Все проверки','All checks') + f' ({len(steps)})</summary>'
                         + listing(steps) + '</details>' if steps else '') + '</footer>')
        body.append(fold(f'proof-{i}', tr('Свидетельства и решение','Evidence and decision'),
                         fields(sections.pop(key))) + '</article>')
    return ''.join(body) + '</section>'


def roadmap(data, tr):
    steps = data['roadmap']
    later = ''.join('<div class="deferred"><p><strong>' + esc(step['action']) + '</strong></p>'
                    + '<p>' + esc(step['reason']) + '</p><code>' + esc(step['source']) + '</code>'
                    + '<p><b>' + tr('Сигнал автора','Suggested trigger') + '</b> · '
                    + esc(step['trigger']) + '</p></div>' for step in steps['later'])
    blocks = [(tr('Сейчас','Now'), '<p>' + esc(data['first']) + '</p>'),
              (tr('Затем','Next'), listing(steps['next'])), (tr('Отложить','Later'), later or '<p>—</p>')]
    return ('<section id="roadmap"><h2>' + tr('Дорожная карта','Roadmap') + '</h2><div class="roadmap">'
            + ''.join(f'<article><h3><small>0{i}</small>{title}</h3>{body}</article>'
                      for i, (title, body) in enumerate(blocks, 1)) + '</div></section>')


def evidence(data, tr):
    names = area_names(data)
    rows = data['areas']
    sources = program_sources(data, tr)
    body = ['<section id="evidence"><h2>', tr('Направления практик','Practice areas'), '</h2>',
            '<p class="muted">', tr('SKIPPED обозначает пропуск в заметках проверяющего. Источники программы показаны отдельно. Статус по тексту не вычисляется.',
                                    'SKIPPED marks a missing reviewer note. Program sources are separate. No verdict is inferred from prose.'),
            '</p><nav class="index" aria-label="' + tr('Направления практик','Practice areas') + '">']
    for code, note in rows.items():
        style = 'skip' if note == 'SKIPPED' else 'listed'
        body.append(f'<a class="{style}" href="#area-{code}" title="{esc(names[code])}">{code}</a>')
    body.append('</nav><div class="areas">')
    for code, note in rows.items():
        body.append(f'<article id="area-{code}"><h3><code>{code}</code>{esc(names[code])}</h3><div>'
                    + ('<p class="muted">SKIPPED</p>' if note == 'SKIPPED' else '<p>' + esc(note) + '</p>'))
        if code in sources:
            body.append(fold('source-' + code, tr('Источники программы','Program sources'),
                             fields(sources[code])))
        body.append('</div></article>')
    return ''.join(body) + '</div></section>'


def rechecks(data, tr):
    diff = data.get('backlog', {}).get('comparison', {})
    if not diff.get('previous'):
        return ''
    summary = ['<section id="rechecks"><h2>', tr('Повторная приёмка','Rechecks'), '</h2>']
    summary.append('<h3>' + tr('Предыдущий срез','Previous snapshot') + ' · ' + esc(diff['previous']) + '</h3>')
    for kind, title, value, checks in backlog.recheck_groups(data['backlog'], tr):
        summary.append(f'<p class="change {kind}"><b>{title}</b> · {esc(value)}</p>')
        if checks:
            summary.append('<div class="record">' + fields(checks) + '</div>')
    summary.append('</section>')
    return ''.join(summary)


def records(data, tr, sections, appendices):
    # Keep the full source material, including legacy and future program fields.
    represented = {'TLDR', tr('Границы проверки','Scope'), tr('Сохранить','Keep'),
                   tr('Главные риски','Main risks'), tr('Направления в выборке','Sample by area'),
                   tr('Пробелы и следующие проверки','Gaps and next checks'), tr('Предложения','Proposals'),
                   tr('Сейчас','Now'), tr('Затем','Next'), tr('Отложить','Later')}
    represented.add(tr('Расследовать до передачи','Investigate before handoff'))
    represented.add(tr('Повторная приёмка', 'Rechecks'))
    represented.update(task['key'] + ' · ' + task['priority'] for task in data['tasks'])
    body = ['<section id="records"><h2>', tr('Основания и приложения','Evidence and appendices'), '</h2>']
    if 'sampleWarning' in data:
        body.append('<p class="notice">' + esc(data['sampleWarning']) + '</p>')
    for i, (title, pairs) in enumerate(sections.items()):
        if title == tr('Покрытие программы','Program coverage'):
            n = len(list(review_status.coverage_labels(data['coverageSummary'], tr)))
            body.append('<div id="coverage" class="record"><h3>' + title + '</h3>' +
                        fields(pairs[:n]) + fold('coverage-raw', tr('Данные программы','Program data'),
                                                fields(pairs[n:])) + '</div>')
        elif title not in represented:
            body.append(fold('record-' + str(i), title, fields(pairs)))
    for name, raw in appendices:
        body.append(fold(name, name + ' · JSON', '<pre>' + esc(raw) + '</pre>'))
    body.append('<p class="digest">' + tr('Каталог','Catalog') + ' · SHA-256 <code>'
                + esc(data['digest']) + '</code></p></section>')
    return ''.join(body)


def html(data, sections, appendices):
    tr = labels(data)
    lang = data['lang']
    style = Path(__file__).with_name('brief.css').read_text(encoding='utf8')
    theme = choices('theme', [('auto', tr('Авто','Auto')), ('light', tr('Светлая','Light')),
                              ('dark', tr('Тёмная','Dark'))])
    nav = [('tasks', tr('Задачи','Tasks')), ('roadmap', tr('План','Roadmap')),
           ('evidence', tr('Практики','Practices')), ('records', tr('Детали','Details'))]
    if data.get('investigations'):
        nav.insert(0, ('investigations', tr('Расследовать', 'Investigate')))
    links = ''.join(f'<a href="#{key}">{value}</a>' for key, value in nav)
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PraxisLint · {esc(data['revision'])}</title>
<style>{style}</style></head>
<body id="top">
<header class="mast"><div class="wrap bar">
  {pl.logo(dark=True)}
  <nav aria-label="{tr('Разделы отчёта','Report sections')}">{links}</nav>
  <fieldset><legend class="sr">{tr('Тема','Theme')}</legend>{theme}</fieldset>
</div></header>
<main class="wrap">
{intro(data, tr, sections)}
{continuation(data, tr, sections)}{coverage(data, tr)}
<section class="concerns" id="concerns">
 <div><h2>{tr('Главные риски','Main risks')}</h2>{listing(data['risks'])}</div>
 <div><h2>{tr('Пробелы и следующие проверки','Gaps and next checks')}</h2>{listing(data['gaps'])}</div>
</section>
{decisions(data, tr)}
{tasks(data, tr, sections)}
{rechecks(data, tr)}
{roadmap(data, tr)}
{topic_html(data, tr)}{evidence(data, tr)}
{records(data, tr, sections, appendices)}
</main>
<footer class="wrap end">PraxisLint · {pl.PRODUCT_VERSION} <a href="#top">{tr('Наверх','Back to top')} ↑</a></footer>
</body></html>"""
