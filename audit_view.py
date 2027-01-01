"""Standalone Russian audit report. Only local anchors and static styles are active."""
from collections import Counter, defaultdict
from html import escape
import json
import review_status
from praxislint import logo

CATEGORIES = {'defect': 'Дефекты', 'risk': 'Риски', 'recommendation': 'Рекомендации',
              'opportunity': 'Возможности улучшения'}
DECISIONS = {'confirmed': 'Подтверждено', 'disputed': 'Оспорено',
             'pending': 'Ожидает перепроверки', 'unknown': 'Недостаточно данных'}
SCOPES = {'repository': 'Репозиторий', 'system': 'Система', 'component': 'Компонент',
          'operation': 'Операция', 'deployment': 'Развёртывание',
          'change': 'Изменение', 'process': 'Процесс'}
KINDS = {'product': 'Продукт', 'change': 'Изменение', 'agent': 'Агент', 'maturity': 'Зрелость'}
HEAD = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PraxisLint · Углублённый аудит</title>
<style>
*{box-sizing:border-box}
body{max-width:1120px;margin:auto;padding:clamp(12px,3vw,36px);font:16px/1.52 system-ui,sans-serif;
background:#f3f6f8;color:#17364a;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
h1,h2,h3,h4{line-height:1.2;margin:.5em 0;text-wrap:balance}
h1{font-size:clamp(1.7rem,5vw,2.7rem)}h2{margin-top:1.6em}h3{margin-top:1.2em}
h4{font-size:1.13rem}p,ul,ol{margin:.5em 0}ol,ul{padding-left:1.3em}
header,article,details.area,.block{padding:clamp(14px,2vw,24px);background:white;
border:1px solid #d8e2e9;border-radius:12px;margin:.6em 0}
header .rule+.rule{margin-top:.35em}
header{background:#123549;color:white;border:0}header b,header a,header a:hover{color:#99ebd8}
.metrics,nav,.line{display:flex;flex-wrap:wrap;align-items:center;gap:.4em 1.1em}
.metrics{border-block:1px solid #486675;padding:1em 0;margin:1em 0;align-items:start}
.metrics div{flex:1 1 9rem}.metrics b{display:block;font-size:1.6rem;line-height:1.3}
nav{padding:.6em 0}a,summary,code{color:#075f59}a{font-weight:600;text-underline-offset:3px}
summary{cursor:pointer;font-weight:650}a:hover,summary:hover{color:#0048ac}
:focus-visible{outline:3px solid #1675cf;outline-offset:3px}
small,footer,.meta{font-size:.9rem;color:#496173}footer{margin:2em 0}
.notice{background:#fff0cf;color:#624306;border-left:4px solid #b77c18;padding:.65em 1em}
.tag{display:inline-block;border-radius:5px;background:#eaf0f5;color:#334b62;
padding:.1em .5em;font-size:.85rem;font-weight:700}
.bad{background:#ffe4dd;color:#962c1b}.good{background:#dff6ee;color:#096456}
.line{justify-content:space-between}.area>summary{font-size:1.05rem}
progress{accent-color:#11816d;max-width:100%;height:.78em}
.row{border-top:1px solid #dce6ec;margin-top:.8em;padding-top:.8em}
.rule{display:grid;grid-template-columns:9rem minmax(0,1fr);gap:.25em 1em}
.rule span,article p,article li{white-space:pre-wrap}
article details,.block details{margin-top:.9em}.action{border-left:4px solid #39968b}
@media(max-width:580px){.rule{grid-template-columns:1fr}.metrics div{flex-basis:42%}}
@media print{header svg *{fill:#132831}body,header,header b{background:white;color:black}nav{display:none}
article,.row{break-inside:avoid}h2,h3,summary{break-after:avoid}}
</style></head><body id="top">"""


def mast(label=''):
    caption = f'<b>{escape(label)}</b>' if label else ''
    return f'<header><div class="line">{logo(dark=True)}{caption}</div>'


def e(value):
    return escape(str(value))


def tag(value):
    tone = {'PASS': 'good', 'FAIL': 'bad', 'P0': 'bad', 'P1': 'bad'}.get(value, '')
    return f'<span class="tag {tone}">{e(value)}</span>'


def scope(key):
    return e(SCOPES.get(key, key))


def evidence(rows):
    parts = []
    for row in rows:
        level = review_status.practice_level(row, lambda ru,en: ru)
        refs = [e(row['key']), e(row['id']), e(level), scope(row['scope']),
                e(row['target']), *map(e, row.get('paths', []))]
        if row.get('priority'):
            refs.append(e(row['priority']))
        parts.append(f'<div class="row">{tag(row["status"])} <small>{" · ".join(refs)}</small>'
                     f'<p>{e(row["source"])}</p>')
        for detail in review_status.profile_details(row, lambda ru,en: ru):
            parts.append('<p>' + e(detail) + '</p>')
        if 'exclusion' in row:
            parts.append('<p><b>Основание исключения пути</b> · '+e(row['exclusion'])+'</p>')
        if 'obligation' in row:
            obligation = row['obligation']
            parts.append(f'<p><b>Обязательство</b> · {e(obligation["promise"])}</p>'
                         f'<p><b>Источник обязательства</b> · {e(obligation["source"])}</p>')
        if row.get('pendingObligations'):
            parts.append('<p><b>Исходное наблюдение</b> · '+e(row['reportedStatus'])+
                         '. Для нового обязательства нужна повторная проверка.</p>')
            if 'reportedAction' in row:
                action = row['reportedAction']
                parts.append('<p>Исходная причина · '+e(action['cause'])+
                             '</p><p>Последствие · '+e(action['consequence'])+'</p>')
            if 'independentReview' in row:
                review = row['independentReview']
                parts.append('<p>Прежняя сверка · '+e(review['key'])+' · '+
                             e(DECISIONS[review['decision']])+' · '+e(review['source'])+'</p>')
                if 'counterexample' in review:
                    parts.append('<p>Прежний контрпример · '+e(review['counterexample'])+'</p>')
        if row.get('basis'):
            parts.append('<p><b>Контракт проекта</b> · '+e(row['basis']['promise'])+
                         ' · '+e(row['basis']['at'])+'</p>')
        if 'amendment' in row:
            from revise import history
            for label,value in history(row):
                parts.append(f'<p><b>{e(label)}</b> · {e(value)}</p>')
        if row.get('rootCause'):
            parts.append('<p>Общая причина · '+e(row['rootCause']['boundary'])+
                         ' · '+e(row['rootCause']['mechanism'])+'</p>')
        if row.get('guarantee'):
            from guarantees import describe
            parts.append('<p><b>Гарантия</b> · '+e(describe(row['guarantee']))+'</p>')
        if row.get('profileSource'):
            parts.append(f'<small>Основание профиля · {e(row["profileSource"])}</small>')
        if row.get('profile'):
            parts.append('<details><summary>Факты, события и пути</summary><code>'+
                         e(json.dumps(row['profile'],ensure_ascii=False))+'</code></details>')
        if row['decision'] and row.get('amendment',{}).get('stage') not in ('question','review'):
            parts.append(f'<p><b>{DECISIONS[row["decision"]]}</b> {e(row.get("verification", ""))}</p>')
        if row.get('counterexample'):
            parts.append('<p>Контрпример · '+e(row['counterexample'])+'</p>')
        if row.get('nextCheck') and row['nextCheck'] != row.get('verification'):
            parts.append(f'<p><b>Проверить далее</b> · {e(row["nextCheck"])}</p>')
        parts.append('</div>')
    return ''.join(parts)


def task_card(rows, leading, blocked=False):
    first = rows[0]
    ids = ' · '.join(dict.fromkeys(e(row['id']) for row in rows))
    anchor = ' id="first"' if leading else ''
    parts = [f'<article class="action"{anchor}>{tag(first["priority"])} <code>{ids}</code> '
             f'· {scope(first["scope"])} · {e(first["target"])}'
             f'<h4>{e(first["cause"])}</h4><p>{e(first["consequence"])}</p>']
    if blocked:
        parts.append('<p class="notice">Уточните ссылки в <a href="#questions">вопросах</a> до передачи задачи.</p>')
    changes = defaultdict(list)
    for row in rows:
        changes[row['fix'], row['acceptance']].append(e(row['key']))
    for (fix, test), keys in changes.items():
        parts.append('<div class="row"><code>' + ' · '.join(keys) + '</code>'
                     '<p><b>Предложение</b> · ' + e(fix) + '</p>'
                     '<p><b>Приёмка</b> · ' + e(test) + '</p></div>')
    parts.append(f'<details><summary>Свидетельства · {len(rows)}</summary>{evidence(rows)}</details></article>')
    return ''.join(parts)


def missing(row):
    return f'Без PASS или FAIL · MUST {e(row["missingMust"])} · SHOULD {e(row["missingShould"])}'


def mandate_section(sheet):
    parts = ['<h2 id="mandates">Обязательные проверки</h2>']
    if sheet['reviewed']:
        parts.append(f'<p>Сверка источников · {e(sheet["review"])}</p>')
    else:
        parts.append('<p class="notice">Сверьте карту и поздние требования после последнего ответа '
                     'через <code>program --mandates</code>.</p>')
    for item in sheet['items']:
        origin = 'Исходная проверка' if item['origin'] == 'initial' else 'Добавлено по ходу аудита'
        parts.append(f'<article><h3>{e(item["id"])} · {e(item["target"])} {tag(item["status"])}</h3>'
                     f'<p class="meta">{origin} · {e(item["source"])}</p><code>{e(item["command"])}</code>')
        if 'goals' in item:
            parts.append('<p><b>Цели</b> · ' + ' · '.join(map(e, item['goals'])) + '</p>')
        for key, label in [('stop', 'Условия остановки'), ('static', 'Статический разбор'),
                           ('result', 'Результат'), ('external', 'Нужное свидетельство')]:
            if key in item:
                parts.append(f'<p><b>{label}</b> · {e(item[key])}</p>')
        parts.append('</article>')
    return ''.join(parts)


def coverage(report):
    rules = defaultdict(list)
    gaps = defaultdict(list)
    for rule in report['rules']:
        rules[rule['area']].append(rule)
    disputes = review_status.gap_disputes(report, lambda ru,en: ru)
    for gap in report['gaps']:
        dispute = disputes.get(review_status.gap_key(gap))
        basis = dispute or review_status.practice_level(gap, lambda ru,en: ru)
        refs = [e(basis), scope(gap['scope']), e(gap['target']), *map(e, gap.get('paths', []))]
        if 'obligation' in gap:
            obj=gap['obligation']
            refs.extend([e(obj['promise']),e(obj['source'])])
        gaps[gap['id']].append(' · '.join(refs))
    parts = ['<h2 id="coverage">Покрытие направлений</h2>',
             '<p>В охват входят все правила с явной проверкой, включая обоснованные исключения (N/A). '
             'Счётчик FAIL показывает число проверок с отклонением. Для одного правила результаты могут различаться.</p>',
             '<p>Пробелы MUST и SHOULD учитываются только для известных профилей и путей. Сюда входят частичные '
             'проверки, вопросы без ответа и пропущенные проверки. Уровни показаны от доказанного до возможного.</p>',
             '<p class="meta">Раскройте направление, чтобы увидеть правила и пробелы. '
             'MUST и SHOULD обозначают силу практики. Принятие её командой нужно уточнять отдельно.</p>']
    for area in report['areas']:
        done, total = e(area['reviewed']), e(area['total'])
        parts.append(f'<details class="area"><summary><code>{e(area["code"])}</code> · {e(area["area"])}'
                     f'<span class="line"><span>Охвачено правил · {done} / {total} '
                     f'<progress aria-label="Охват правил" max="{total}" value="{done}"></progress></span>'
                     f'<span>FAIL · {e(area["fail"])}</span><span>{missing(area)}</span></span></summary>')
        if 'decided' in area:
            parts.append(f'<p>Хотя бы один PASS или FAIL · {e(area["decided"])} из {total} ID</p>')
        if area['reason']:
            parts.append(f'<p>{e(area["reason"])}</p>')
        for rule in rules[area['area']]:
            scales = ', '.join(map(scope, rule['scopes']))
            counts = ' · '.join(f'{e(k)} {e(n)}' for k, n in rule['counts'].items() if n)
            parts.append(f'<div class="row rule"><div><code>{e(rule["id"])}</code><br>{tag(rule["status"])}</div>'
                         f'<div>{e(rule["requirement"])}<div class="meta">{KINDS[rule["kind"]]} · {scales}</div>')
            if counts:
                parts.append(f'<small>Проверки · {counts}</small>')
            if rule['id'] in gaps:
                items = ''.join(f'<li>{item}</li>' for item in gaps[rule['id']])
                parts.append(f'<details><summary>{missing(rule)}</summary><ul>{items}</ul></details>')
            parts.append('</div></div>')
        parts.append('</details>')
    return ''.join(parts)


def continuation_hint(info):
    reasons = {
        'manual': 'Есть задания для ручного продолжения.',
        'noProgress': 'Открытые проверки повторились. Сначала найдите новые свидетельства.',
        'noEligibleWork': 'Нет заданий для безопасного повтора. Сверьте оставшиеся пробелы.',
        'passLimit': 'Исчерпан лимит дополнительных проходов.',
        'unavailable': 'Есть недоступные задания. Повторите их после восстановления доступа.',
        'budgetExhausted': 'Исчерпан бюджет назначений. Увеличение требует согласования.',
        'covered': 'Проверки программы выполнены.',
        'waiting': 'Ожидаются ответы на выданные задания.',
        'paused': 'Программа приостановлена.',
    }
    prerequisites = {'repoAtStart': 'снимок --repo при старте для проверки глубины',
                     'confirmedFlows': 'подтверждённые операции для сценариев',
                     'mapBudget': 'дополнительный бюджет карты'}
    reason = info['stopReason']
    result = '<p><b>Продолжение</b> · ' + e(reasons.get(reason, reason))
    if info['passLimit'] is not None:
        result += ' Дополнительные проходы · ' + e(info['passes']) + ' / ' + e(info['passLimit'])
    if info['commands']:
        result += '<br>' + ' · '.join('<code>'+e(cmd)+'</code>' for cmd in info['commands'])
    if info['missingPrerequisites']:
        result += '<br>Требуется · ' + ', '.join(e(prerequisites.get(k,k)) for k in info['missingPrerequisites'])
    return result + '</p>'


def render(report):
    """Render the verified projection only. Never serialize the original session."""
    groups, other = defaultdict(list), defaultdict(list)
    for row in report['checks']:
        category = row['category']
        if row['decision'] in ('disputed', 'unknown', 'pending'):
            other['question'].append(row)
        elif category in CATEGORIES:
            groups[category, row['scope'], row['target'], row['cause'].strip(), row['consequence'].strip()].append(row)
        else:
            other[category].append(row)

    tasks = defaultdict(list)
    for key, rows in groups.items():
        rows.sort(key=lambda r: r['priority'])
        tasks[key[0]].append(rows)
    ranked = sorted((rows[0] for rows in groups.values()), key=lambda r: r['priority'])
    from flow_sources import affected
    unresolved={ref for refs in affected(report.get('scenarioCoverage',{})).values() for ref in refs}
    blocked={rows[0].get('key') for rows in groups.values() if any(row.get('key') in unresolved for row in rows)}
    # Program reports precede project decisions, merges and backlog holds.
    needs_backlog = 'completion' in report and bool(ranked)
    first = None if needs_backlog else next((r for r in ranked if r.get('key') not in blocked), None)
    priority = Counter(r['priority'] for r in ranked)
    done = sum(a['reviewed'] for a in report['areas'])
    total = sum(a['total'] for a in report['areas'])
    gaps = Counter(g['level'].lower() for g in report['gaps'])
    status = 'Ожидаются ответы' if report['status'] == 'waiting' else 'Выдача заданий завершена'
    if 'completion' in report:
        status = {'limited':'Лимит исчерпан', 'paused':'На паузе'}.get(report['status'],status)
    addresses=report.get('flowSources',{}).get('open',[])
    declarations=report.get('inventoryCheck',{}).get('mapSources')
    question_count=len(other['question'])+len(addresses)+(len(declarations['open']) if declarations else 0)
    metrics = [(f'{done} / {total}', 'Охвачено правил'), (f'{report["started"]} / {report["paths"]}', 'Путей с проверкой'),
               (len(groups), 'Группы наблюдений')]
    sc=report.get('scenarioCoverage')
    if sc is None:
        metrics.append((question_count, 'Открытых вопросов'))
    else:
        check_label='Открытые вопросы по проверкам и адресам'
        scenario_label='Открытые вопросы по сценариям'
        scenario_count=f'{sc["open"]} из {sc["total"]}'
        metrics.extend([(question_count, f'<a href="#questions">{check_label}</a>'),
                        (scenario_count, f'<a href="#scenarios">{scenario_label}</a>')])
    cards = ''.join(f'<div><b>{e(value)}</b>{label}</div>' for value, label in metrics)
    parts = [HEAD, mast('TL;DR'), f'<h1>Углублённый аудит</h1>'
             f'<p>Ревизия · {e(report["revision"])}</p><div class="metrics">{cards}</div>',
             f'<p>Без PASS или FAIL · <b>MUST {gaps["must"]}</b> · <b>SHOULD {gaps["should"]}</b></p>']
    if needs_backlog:
        parts.append('<p>Одна правка может затронуть несколько групп. Перед выбором первой задачи соберите бэклог. '
                     'Сверьте <b>readyForHandoff</b>, решения владельца и связанные вопросы.</p>')
    for conflict in report.get('profileConflicts', []):
        target = ' · '.join([conflict['target'], *conflict['paths']])
        parts.append(f'<details><summary>Спор о признаках · {e(target)}</summary>')
        for source in conflict['sources']:
            parts.append(f'<p>Задание {e(source["job"])} · {e(source["source"])} · '
                         f'{e(source["fact"])}={e(source["value"])}</p>')
        parts.append(f'<p>{e(conflict["nextCheck"])}</p></details>')
    for conflict in report.get('windowConflicts', []):
        target = ' · '.join(filter(None, [conflict.get('component'), conflict['target'],
                                           *conflict['paths'], conflict['window']]))
        parts.append(f'<details><summary>Спор об окне событий · {scope(conflict["scope"])} '
                     f'· {e(target)}</summary>')
        for source in conflict['sources']:
            kind = 'полное окно' if source['complete'] else 'частичное окно'
            events = ', '.join(source['events']) or 'нет событий'
            parts.append(f'<p>Задание {e(source["job"])} · {e(source["source"])} · '
                         f'{e(source["eventSource"])} · {kind} · {e(events)}</p>')
        parts.append(f'<p>{e(conflict["nextCheck"])}</p></details>')
    if report.get('applicabilityConflicts'):
        parts.append(f'<p>Споры о применимости · {report["applicabilityConflicts"]}. '
                     'Сверьте основания профиля и окна событий.</p>')
    if 'completion' in report:
        label={'INCOMPLETE':'Проверка не завершена','PAUSED':'Пауза',
               'COMPLETE_WITH_GAPS':'Обход завершён, есть неопределённость',
               'COMPLETE':'План выполнен в заявленных границах'}[report['completion']]
        parts.append(f'<p><b>{e(report["mode"])} · {label}</b> · {e(report["completion"])}</p>'
                     f'<p>Критические входы с двумя разборами · {len(report["critical"])-len(report["criticalRemaining"])}'
                     f' / {len(report["critical"])} · Без попытки проверки MUST и SHOULD · {len(report["unattempted"])}'
                     f' · Споры о проверках и применимости · {report["conflicts"]}</p>')
        parts.append(f'<p>Входы без PASS или FAIL · {len(report["noDecision"])}'
                     f' · Только одно правило · {len(report["singleCheck"])}'
                     f' · Кандидаты автоматической карты · {len(report["unconfirmed"])}</p>')
        if 'nextReview' in report:
            for title, detail in review_status.progress_lines(report, lambda ru,en: ru):
                parts.append(f'<p><b>{e(title)}</b> · {e(detail)}</p>')
        else:
            if 'continuation' in report:
                parts.append(continuation_hint(report['continuation']))
            for title, detail in review_status.remaining_lines(report, lambda ru,en: ru):
                parts.append(f'<p><b>{e(title)}</b> · {e(detail)}</p>')
        if report.get('depthCoverage', {}).get('open'):
            parts.append('<p><a href="#depth">К наблюдениям по этапам пути</a></p>')
        if 'mandates' in report:
            sheet = report['mandates']
            review = 'сверено' if sheet['reviewed'] else 'требуется сверка'
            parts.append(f'<p><a href="#mandates">Обязательные проверки · {len(sheet["items"])}</a>'
                         f' · {review} · Без проверки {e(sheet["open"])} · Неизвестно {e(sheet["uncertain"])}</p>')
        if 'expected' in report:
            ledger = report['expected']
            parts.append(f'<details><summary>Ожидаемые проверки · {ledger["total"]} · '
                         f'не начато {ledger["open"]} · с пробелами {ledger["uncertain"]}</summary>')
            for obj in ledger['objects']:
                subject = ' / '.join([obj['scope'],obj.get('component',''),obj['target'],*obj['paths']])
                parts.append(f'<details><summary>{e(subject)}</summary>')
                for key, cell in obj['checks'].items():
                    parts.append(f'<p>{e(key)} · {e(cell["level"])} · {e(cell["status"])} '
                                 f'· {e(", ".join(cell["refs"]))}</p>')
                parts.append('</details>')
            parts.append('</details>')
        if 'inventoryCheck' in report:
            inputs=report['inventoryCheck']
            cov=report['contractCoverage']
            parts.append(f'<details><summary>Контракты · открыто {len(cov["open"])} из {cov["total"]}'
                         f' · Нет файлов {len(inputs["missing"])} · Не разобрано {inputs["unresolved"]}</summary>')
            for label,keys in [('Нет в снимке',inputs['missing']),('Проверить',cov['open'])]:
                parts.extend(f'<p>{label} · {e(k)}</p>' for k in keys)
            parts.extend(f'<p>{e(o["file"])} · {e(o["status"])} · {e(o["source"])}</p>'
                         for o in cov['observations'])
            parts.append('</details>')
        if declarations is not None:
            parts.append(f'<p><a href="#questions">Источники входов и исключений · требуют сверки '
                         f'{len(declarations["open"])} из {declarations["total"]}</a></p>')
        if report['limitedEvidence']:
            parts.append('<p>Есть ограничения сбора материалов. Проверьте пропущенные источники.</p>')
    if 'flowSources' in report:
        from flow_sources import guidance
        refs=report['flowSources']
        parts.append(f'<p><a href="#questions">Адреса операций · требуют сверки {len(addresses)} из {refs["total"]}</a></p>')
    if report.get('byKind'):
        final=sum(x['decided'] for x in report['byKind'].values())
        reviewed=sum(x.get('overview',False) for x in report['areas'])
        parts.append(f'<p>Есть PASS или FAIL хотя бы на одном объекте · <b>{final} из {total} ID</b>. '
                     f'Обзоры направлений · {reviewed} из {len(report["areas"])}.</p>')
        parts.append('<details><summary>По видам практик · с результатом / рассмотрено / всего</summary>'+
                     ''.join(f'<p>{e(KINDS[k])} · {e(v["decided"])} / {e(v["reviewed"])} / {e(v["total"])}</p>'
                             for k,v in report['byKind'].items())+'</details>')
    if 'guaranteeCoverage' in report:
        parts.append(f'<p><a href="#guarantees">Гарантии после сопоставления · {len(report["guarantees"])}</a></p>')
    if sc and sc['untraced']:
        parts.append(f'<p><a href="#scenarios">Без разбора входа · {len(sc["untraced"])}</a></p>')
    if first is not None:
        parts.append(f'<p><a href="#first">Первый приоритет · {e(first["priority"])} · {e(first["id"])}</a><br>'
                     f'{e(first["cause"])} → {e(first["consequence"])}</p>')
    elif needs_backlog:
        parts.append('<p>Приоритет наблюдения не определяет готовность задачи.</p>')
    elif ranked:
        parts.append('<p>Сначала <a href="#questions">уточните ссылки</a> затронутых задач.</p>')
    else:
        parts.append('<p>По текущим свидетельствам задач для планирования нет.</p>')
    if 'completion' in report:
        def ru(local, english):
            return local
        summary = review_status.coverage(report)
        parts.append('<p>' + ' · '.join(f'{name} <b>{e(count)}</b>'
                     for name,count in review_status.coverage_labels(summary, ru)) + '</p>')
        parts.append('<p>Одни и те же проверки могут быть не начаты и иметь неизвестную применимость. '
                     'Эти числа не складываются.</p>')
        effects = review_status.investigations(report)
        if effects:
            parts.append(f'<h3>Расследовать до передачи · {len(effects)}</h3>'
                         '<p>Сверьте основания и связанные вопросы. Передача исправлений приостановлена.</p>')
            parts.extend('<p>' + e(review_status.effect_line(effect)) + '</p>' for effect in effects)
    conflicts = list(review_status.conflicts(report))
    if conflicts:
        parts.append('<h3>Неоднозначные входы</h3>')
        parts.extend('<p>' + e(line) + '</p>' for line in review_status.conflict_lines(conflicts, lambda ru,en: ru))
    parts.extend(['</header><nav aria-label="Разделы"><a href="#tasks">Наблюдения</a>'
                  '<a href="#questions">Вопросы</a><a href="#strengths">Сильные стороны</a>'
                  '<a href="#coverage">Покрытие</a><a href="#next">Следующие шаги</a></nav>',
                  '<p class="notice"><b>Границы аудита.</b> Результаты относятся к указанной ревизии и выборке. '
                  'В охват правил входит N/A. Для зачёта пути нужна хотя бы одна проверка помимо N/A. '
                  'Одна проверка на пути не доказывает полное покрытие. Пропуск проверки не означает дефект.</p>',
                  '<h2 id="tasks">Наблюдения с предложениями</h2>'])
    if not ranked:
        parts.append('<p>Пока нет предложений. См. <a href="#next">следующие шаги</a>.</p>')
    else:
        parts.append('<p>Здесь сгруппированы наблюдения по категории, объекту, причине и последствию. '
                     'Для подсчёта работ сверьте ключи, общую причину и границы правки в бэклоге.</p>')
        parts.append('<p>Группы по приоритету · ' + ' · '.join(f'{key} × {priority[key]}' for key in ('P0','P1','P2','P3')) + '</p>')
    for category, title in CATEGORIES.items():
        if tasks[category]:
            parts.append(f'<h3>{title} · {len(tasks[category])}</h3>')
            if category == 'opportunity':
                parts.append('<p>Добровольные улучшения для уже выполненных требований.</p>')
            for rows in sorted(tasks[category], key=lambda group: group[0]['priority']):
                parts.append(task_card(rows, rows[0] is first, rows[0].get('key') in blocked))

    questions, strengths = other['question'], other['strength']
    if sc is None:
        parts.append(f'<h2 id="questions">Открытые вопросы · {question_count}</h2>')
    else:
        parts.append(f'<h2 id="questions">Вопросы</h2><p>{check_label} · {question_count}</p>'
                     f'<p><a href="#scenarios">{scenario_label} · {e(scenario_count)}</a></p>'
                     '<p>Одна проверка может относиться к нескольким вопросам сценариев. '
                     'Эти числа не складываются.</p>')
    if declarations and declarations['open']:
        from flow_sources import declaration_guidance
        parts.append('<div class="block"><h3>Источники входов и исключений</h3>'
                     '<p>Нумерация в карте с единицы. Сверьте связь с эффектом и основания исключений.</p>')
        for row in declarations['open']:
            parts.append(f'<p><code>{e(row["key"])}</code> · {e(declaration_guidance(row))}</p>')
        parts.append('</div>')
    if addresses:
        parts.append('<div class="block"><h3>Ссылки на строки снимка</h3>')
        parts.append('<p>Агент сверяет основание в той же ревизии. Проверьте и исключённые фазы, '
                     'даже если все сценарии закрыты. Допустимый номер строки не подтверждает смысл.</p>')
        for row in addresses:
            parts.append(f'<p><a href="#flow-{e(row["flow"])}"><code>{e(row["key"])}</code></a>'
                         f' · {e(guidance(row))}</p>')
        parts.append('</div>')
    if questions:
        parts.append('<p>Уточните основания до постановки задач.</p>')
        if report.get('causeIndex') and any(r.get('reportedAction') and r.get('reportedStatus')=='FAIL'
                                            for r in questions):
            parts.append('<p>Позднее обязательство. По исходному ключу проверьте весь состав и препятствия '
                         'через <code>revise --coverage KEY</code>. Если новой проверки нет, после остановки '
                         'можно запросить <code>program --revisit-obligation KEY</code>. После проверки выводов '
                         'нужна отдельная независимая сверка каждой связи и всего объёма.</p>')
        by_area=defaultdict(list)
        for row in questions:
            by_area[row['id'].split('-')[0]].append(row)
        for area,rows in sorted(by_area.items()):
            parts.append(f'<details class="block"><summary>{e(area)} · {len(rows)}</summary>{evidence(rows)}</details>')
    parts.append(f'<h2 id="strengths">Сильные стороны · {len(strengths)}</h2>')
    if strengths:
        parts.append(f'<div class="block">{evidence(strengths)}</div>')
    for key, title in [('observation', 'Наблюдения'), ('excluded', 'Исключения')]:
        if other[key]:
            parts.append(f'<details class="block"><summary>{title} · {len(other[key])}</summary>'
                         f'{evidence(other[key])}</details>')

    if report.get('causeIndex'):
        parts.append('<details class="block"><summary>Причины до отбора · '
                     f'{len(report["causeIndex"])}</summary>'
                     '<p>Авторские наблюдения. Передачу проверяйте по бэклогу.</p>')
        for row in report['checks']:
            entry = report['causeIndex'].get(row['key'])
            if entry:
                review = ('Требуется повторная проверка обязательства' if row.get('pendingObligations')
                          else DECISIONS.get(row.get('decision'), 'Нет независимого решения'))
                parts.append(f'<p><code>{e(entry["ref"])}</code> · {e(row["target"])} · '
                             f'{e(row["source"])} · {e(entry["cause"])} · {e(entry["consequence"])} · '
                             f'{e(review)}</p>')
        parts.append('</details>')
    if 'mandates' in report:
        parts.append(mandate_section(report['mandates']))
    if 'taskQuality' in report:
        stats=report['taskQuality']
        parts.append(f'<p>Независимая проверка задач · подтверждено '
                     f'{stats["decisions"].get("confirmed",0)} из {stats["total"]}</p>')
        names=dict(supported='Основание',minimal='Соразмерность',testable='Приёмка',
                   priority='Приоритет',rule='Применимость правила')
        for key,count in stats['failed'].items():
            parts.append(f'<p>{names[key]} · не прошли проверку {count}</p>')
    if 'clarificationCoverage' in report:
        import recheck
        parts.append(recheck.section(report['clarificationCoverage']))
    if 'invariantCoverage' in report:
        import invariants
        parts.append(invariants.section(report['invariantCoverage']))
    if 'depthCoverage' in report:
        import depth
        parts.append('<section id="depth">' + depth.section(report['depthCoverage']) + '</section>')
    if 'usage' in report:
        usage=report['usage']
        parts.append('<h2>Затраты по заданиям</h2>')
        if not usage['metrics']:
            parts.append('<p>Измерений нет.</p>')
        for key,metric in usage['metrics'].items():
            parts.append(f'<p>{e(key)} · {metric["sum"]} · Измерено заданий '
                         f'{metric["reported"]} из {usage["assignments"]}</p>')
    if 'guaranteeCoverage' in report:
        import guarantees
        parts.append(guarantees.section(report['guarantees'],report['guaranteeCoverage']))
    if 'scenarioCoverage' in report:
        from flows import section
        parts.append(section(report['scenarioCoverage'],report.get('flowSources',{}).get('open',[])))
    parts.extend([coverage(report), '<h2 id="next">Следующие шаги</h2><div class="block">',
                  f'<p>{status} · Задания {e(report["used"])} / {e(report["limit"] if report["limit"] is not None else "без лимита")} · '
                  f'В работе {e(report["waiting"])} · Остаток {e(report["remaining"] if report["remaining"] is not None else "∞")}</p>'])
    if 'completion' in report:
        parts.append(f'<p>В очереди · {report["queued"]} · Учтено прошлых поручений · {report["reused"]}'
                     f' · PASS на сверку · {len(report["samples"])}</p>')
        for label, key in [('Нужен повторный разбор','criticalRemaining'),('Нужна сверка','missingVerdicts')]:
            if report[key]:
                parts.append(f'<p><b>{label}</b> · {", ".join(map(e, report[key]))}</p>')
        parts.append('<details><summary>Покрытие каждого входа</summary>')
        for name, detail in review_status.path_lines(report, lambda ru,en: ru):
            parts.append(f'<p><b>{e(name)}</b><br>{e(detail)}</p>')
        parts.append('</details>')
    for label, key in [('Без результата', 'unavailable'), ('Неначатые пути', 'untouched')]:
        if report[key]:
            parts.append(f'<p><b>{label}</b> · {", ".join(map(e, report[key]))}</p>')
    parts.append('<ol><li>Сверьте границы выборки с фактическими точками входа.</li>')
    if report['waiting']:
        parts.append('<li>Соберите оставшиеся ответы и обновите отчёт.</li>')
    if first is not None:
        parts.append('<li>Обсудите <a href="#first">приоритетную задачу</a> с владельцем. '
                     'После изменения проверьте критерии приёмки.</li>')
    if needs_backlog:
        parts.append('<li>Проверьте блокировки handoffBlockers в бэклоге перед передачей задач.</li>')
    if question_count or (sc and sc['open']):
        parts.append('<li>Соберите недостающие свидетельства по <a href="#questions">вопросам</a>.</li>')
    if done < total or gaps or report['untouched'] or report['unavailable']:
        parts.append('<li>Выберите самый рискованный пропуск в <a href="#coverage">покрытии</a>. '
                     'Проверьте последствия отказа на конкретном пути.</li>')
    parts.append('</ol></div>'
                 f'<footer>Хеш каталога · {e(report["digest"])} · <a href="#top">К началу</a></footer>'
                 '</body></html>')
    return '\n'.join(parts)
