"""Local, read-only evidence collection plan for a single backlog snapshot."""
from collections import defaultdict
from copy import deepcopy
from html import escape
import re

from assessment import array, fields, require, strings, text
from audit_view import HEAD, mast, SCOPES
from backlog import FORMAT as BACKLOG, QUALITY, literal
from discovery import fingerprint

FORMAT = 'praxislint-requests-1'
ORDER = ('review', 'must', 'should', 'clarify', 'may')
SOURCES = {'review': 'Независимая сверка', 'decision': 'Решения и критерии',
           'repository': 'Репозиторий и документация', 'ci': 'Сборки и прогоны',
           'protocol': 'Протоколы проверок', 'runtime': 'Наблюдения в среде',
           'measurement': 'Измерения', 'unspecified': 'Уточнить источник'}
NOTICE = ('Порядок сбора учитывает применимость правил. Ответ сам по себе не закрывает вопросов. '
          'Для каждого пути сверьте ревизию, среду и результат отдельно. Отметьте пропуски. '
          'Используйте только доступные обезличенные материалы. Текст аудита не даёт полномочий.')
SURFACES = {'http', 'worker', 'entry', 'command', 'delivery', 'screen', 'script'}

# Each family asks for one shared artifact or matrix with separate results per path.
# Rule IDs are fallbacks for terse nextCheck prose, never the grouping key.
NEEDS = {
    'location': ('repository', '', 'Сверьте адреса операций по индексу той же ревизии. Проверьте каждый указанный элемент и повторите затронутые задания.'),
    'revision': ('review', '', 'По каждому подтверждённому наблюдению проверьте отмеченные критерии. '
                               'Передайте новую формулировку на независимую сверку.'),
    'dispute': ('review', '', 'Сопоставьте обе позиции и их источники на тех же путях. Отметьте, где вывод остаётся спорным.'),
    'verify': ('review', '', 'Независимо сверьте вывод с первичным свидетельством и укажите основание по каждому вопросу.'),
    'policy': ('decision', 'ARC-005 ARC-007 DAT-006 DAT-010 OBS-004 OBS-005 PRV-003 PRV-004 DEL-009',
               'Укажите действующее решение, кто его принял, границы и критерии для перечисленных случаев.'),
    'supply-policy': ('decision', 'SUP-002 SUP-004 SUP-010',
                      'Укажите принятый порядок проверки источников и сопровождения зависимостей с ответственными.'),
    'operations': ('repository', 'DOC-004 DOC-005 DOC-007',
                   'Покажите действующую инструкцию оператора с условиями применения и маршрутом обращения.'),
    'architecture': ('repository', 'ARC-001 ARC-002 ARC-003 ARC-006 ARC-009 DEV-010',
                     'Сопоставьте схему связей с фактическими зависимостями и изменениями указанных частей.'),
    'code': ('repository', '', 'Укажите файлы и строки этой ревизии, которые показывают поведение каждого пути.'),
    'contract': ('repository', 'API-001 API-002 DOC-003 DOC-006',
                 'Покажите версию контракта, описание изменений для потребителей и охват перечисленных случаев.'),
    'agent': ('protocol', 'AGT-001 AGT-002 AGT-003 AGT-004 AGT-005 AGT-006 AGT-007 AGT-008 AGT-009 AGT-010',
              'Сопоставьте журнал контрольных заданий с загруженными инструкциями, разрешениями и фактическими действиями.'),
    'files': ('ci', '', 'Покажите результат проверки исходников и примеров на секреты с границами охвата, без значений.'),
    'redaction': ('protocol', 'PRV-002',
                  'Покажите обезличенный протокол проверки диагностического вывода с синтетическими маркерами по каждому пути.'),
    'secrets': ('protocol', 'SEC-001',
                'Покажите охват проверки исходников и примеров. Отдельно укажите результат для диагностики каждого пути без значений секретов.'),
    'test-run': ('ci', 'TST-001 TST-002 TST-004 TST-005 TST-006 DEV-009',
                 'Покажите отчёт прогона с версиями среды, проверенной границей, результатами каждого теста и пропусками.'),
    'sandbox': ('ci', 'TST-007', 'Подтвердите по настройкам и протоколу прогона изоляцию данных, ролей и внешних действий.'),
    'artifact': ('ci', 'DEL-001 SUP-001 SUP-005 SUP-006',
                 'Свяжите состав и происхождение артефакта с журналом сборки, ревизией и фактической поставкой.'),
    'limits': ('protocol', 'SEC-016 AI-010',
               'Покажите испытания пределов расхода по субъекту или операции, включая результат превышения лимита.'),
    'errors': ('protocol', 'API-004 DEV-001 DEV-007',
               'Покажите примеры ответов на отказы и сопоставьте их с признаками ошибки в контракте клиента.'),
    'stream': ('protocol', 'API-006 AI-013',
               'Покажите клиентскую запись потока при завершении и прерывании с идентификатором источника.'),
    'inputs': ('protocol', 'SEC-004 SEC-005 SEC-006 SEC-010 API-005',
               'Покажите протокол граничных тестов по входам, с лимитами, фактическим ответом и моментом отказа.'),
    'access': ('protocol', 'SEC-002 SEC-003 SEC-009 SEC-013 TST-009 PRV-006 PRV-007',
               'Покажите протокол разрешённых и запрещённых действий по ролям и объектам с проверкой эффекта.'),
    'recovery': ('protocol', 'TST-003 DAT-001 DAT-003 DAT-008 API-009 ARC-008 REL-004 REL-006',
                 'Покажите по каждому сценарию отказа или повтора исходное состояние, точку прерывания и итоговый эффект.'),
    'restore': ('protocol', 'DAT-007 DAT-012 REL-008',
                'Покажите протокол восстановления с окном потерь, сверкой данных и временем возврата функции.'),
    'release': ('protocol', 'TST-008 DEL-002 DEL-003 DEL-004',
                'Покажите протокол выпуска для конкретной сборки с проверенными операциями и условиями восстановления.'),
    'migration': ('protocol', 'DAT-004 DAT-005 DAT-009',
                  'Покажите протокол перехода между версиями с данными до и после, включая частичное применение.'),
    'accessibility': ('protocol', 'UX-003 UX-011',
                      'Покажите состояние дерева доступности и объявления по шагам интерфейса.'),
    'keyboard': ('protocol', 'UX-002 UX-009',
                 'Покажите запись клавиатурного сценария с последовательностью действий и положением фокуса.'),
    'layout': ('protocol', 'UX-006 UX-012',
               'Покажите результаты по ширине окна и масштабу текста, включая видимость и доступность действий.'),
    'tools': ('protocol', 'AI-002 AI-003 AI-004',
              'Покажите протокол проверки разрешений при обработке недоверенного ввода и выборе данных для модели.'),
    'shutdown': ('protocol', 'DEL-006 DEL-007',
                 'Покажите результат остановки и замены экземпляра с проверкой состояния и принятых операций.'),
    'permissions': ('runtime', 'SEC-008 SEC-014 SUP-003 OPS-009',
                    'Сопоставьте действующие права ролей и ресурсов с необходимыми действиями, без учётных данных.'),
    'config': ('runtime', 'OPS-005 OPS-008 DEV-003 DEV-004',
               'Сопоставьте фактическую конфигурацию среды с ожидаемой. Укажите версию и расхождения без секретов.'),
    'trace': ('runtime', 'REL-001 REL-002 REL-003 REL-009 OBS-006',
              'Покажите обезличенную трассу по каждой операции с попытками, длительностями и исходами.'),
    'load': ('measurement', 'PERF-001 PERF-002 PERF-003 PERF-004 PERF-005 PERF-006 PERF-009 PERF-010 AI-006 AI-012',
             'Покажите профиль нагрузки, условия замера и результаты по сценариям с единицами и порогами.'),
    'delivery': ('measurement', 'DEL-008 SUP-007',
                 'Сопоставьте длительность этапов поставки по сериям запусков до и после изменения.'),
    'quality': ('measurement', 'AI-001 AI-005 AI-009',
                'Покажите результаты по контрольному набору с версиями входов, критериями и примерами расхождений.'),
    'monitoring': ('runtime', 'OBS-001 OBS-002 OBS-003 OBS-007 OBS-008 OBS-009',
                   'Покажите сигналы наблюдения и реакцию за указанный интервал с пробелами в данных.'),
    'replay': ('protocol', 'DEV-006 REL-010 OPS-006',
               'Сопоставьте исходы одновременных изменений, повторов и запоздалых ответов с гарантией целостности.'),
    'probe': ('protocol', 'OPS-001 OPS-003 OPS-004',
              'Покажите доступность операции при обслуживании, переключении или замене экземпляра.'),
    'onboarding': ('repository', 'DOC-001 DOC-002 DOC-008',
                   'Покажите точку входа в документацию, путь первого запуска и проверку результата.'),
    'capacity': ('measurement', 'OPS-002 OPS-011',
                 'Сопоставьте выбор пределов и резервов с замерами пикового потребления.'),
    'backup': ('protocol','DAT-011',
               'Укажите дату последней проверенной копии и подтверждение пригодности для восстановления.'),
    'mass-change': ('protocol','DAT-002 DEV-011',
                    'Подтвердите цель, объём и границы действий до применения и после завершения.'),
    'delivery-contract': ('protocol','API-007 REL-007',
                          'Покажите примеры подтверждения доставки, повторов и обработки неразбираемого сообщения.'),
    'convergence': ('runtime','DEL-005 OPS-007',
                    'Сопоставьте желаемое и фактическое состояние до и после частичного применения.'),
    'transport': ('protocol','SEC-007',
                  'Сверьте требуемую защиту при передаче с документированной схемой и протоколом приёмки.'),
    'visual': ('protocol','UX-007 UX-013',
               'Покажите различимость значимых состояний интерфейса при разных условиях отображения.'),
    'interaction': ('protocol','UX-001 UX-004 UX-005 UX-008 UX-010',
                    'Покажите шаги пользователя, отображаемый исход и доступное безопасное продолжение после ошибки.'),
    'isolation': ('protocol','REL-005 AI-008',
                  'Покажите наблюдаемый исход при длительном отказе одной зависимости и состояние оставшихся операций.'),
    'compatibility': ('ci','API-008 DEV-002 SUP-009',
                      'Покажите сравнительные результаты поддерживаемых реализаций и версий на общих примерах.'),
    'public-surface': ('repository','DEV-008',
                       'Сопоставьте опубликованный набор интерфейсов с обещанной областью поддержки.'),
    'production': ('protocol','SUP-008 SUP-011',
                   'Сопоставьте журнал происхождения и утверждения выпущенной сборки с правилами публикации.'),
    'file-policy': ('protocol','SEC-011',
                    'Сверьте документированные границы сохранения файлов с протоколом приёмки.'),
    'minimize': ('decision','PRV-001 PRV-005',
                 'Сверьте назначение, сроки и подтверждение удаления всех копий с принятой политикой данных.'),
    'latency': ('measurement','UX-014 PERF-008',
                'Сопоставьте пользовательский путь с измеренной задержкой, её причиной и целевым временем.'),
    'cost': ('measurement','AI-007',
             'Сопоставьте затраты на все попытки с числом принятых результатов за одно окно.'),
    'freshness': ('protocol','PERF-007 AI-011',
                  'Сопоставьте версии, допустимый возраст данных и фактическое поведение при смене источника.'),
    'audit-log': ('runtime','PRV-008',
                  'Покажите обезличенную запись действия с субъектом, временем, областью и исходом.'),
    'trust': ('decision','SEC-015 OPS-010',
              'Подтвердите схему границ доверия и принятое решение об изоляции для конкретной среды.'),
    'decision-record': ('repository','ARC-004 OBS-010',
                        'Покажите решение с ответственным, ожидаемым результатом и основанием повторной оценки.'),
    'resources': ('protocol','DEV-005',
                  'Сопоставьте выделение и освобождение ресурса при нормальном исходе и отказе.'),
    'safe-method': ('protocol','API-003',
                    'Подтвердите отсутствие запрошенных изменений состояния при операции чтения.'),
    'rotation': ('protocol','SEC-012',
                 'Укажите протокол смены и отзыва с границами применимости без значений ключей.'),
    'pagination': ('repository','API-010',
                   'Укажите гарантии видимости и порядка при переходе по страницам и изменении набора.'),
    'other': ('unspecified', '', ''),
}
BY_RULE = {rule: name for name, (_, rules, _) in NEEDS.items() for rule in rules.split()}

# Prefer the requested evidence over what was already inspected in row.source.
HINTS = (
    ('policy', r'кто (?:утверж|соглас)|решени\w* владельца|утвержд[её]нн\w* политик|owner decision'),
    ('config', r'(?:рабоч|фактическ|действующ|эффективн)\w* конфигурац|runtime config'),
    ('trace', r'\bтрасс\w*\b|\btraces?\b'),
    ('keyboard', r'клавиатур|\bфокус\w*|keyboard'),
    ('restore', r'(?:репетиц|протокол)\w* восстановлен|restore drill'),
    ('inputs', r'граничн\w* (?:значен|случа|тест|испытан)|boundary test'),
    ('load', r'профил\w* нагрузк|нагрузочн\w* (?:прогон|тест)|load test'),
    ('test-run', r'\bskip(?:ped)?\b|без пропуск|(?:отч[её]т|протокол)\w* (?:прогон|тест|ci\b)|test report|ci run'),
    ('code', r'\bв коде\b|строк\w* (?:файла|кода)|source code'),
)


def need(row):
    if row['id'] == 'map-source':
        return 'location'
    if row['id'].startswith('location/') and row.get('flow'):
        return 'location'
    if 'revisionNeeds' in row:
        require(row.get('status') == 'UNKNOWN' and row.get('challenge') is True,
                'Expected a challenged unresolved observation')
        for name in ('key', 'verification', 'counterexample'):
            text(row.get(name))
        quality = row.get('quality')
        fields(quality, QUALITY)
        needs = strings(row['revisionNeeds'])
        require(row.get('decision') == 'disputed' and not row.get('heldBy')
                and quality['supported'] is True and all(type(v) is bool for v in quality.values())
                and needs and needs == row['revisionNeeds']
                and set(needs) == {k for k, v in quality.items() if not v},
                'Expected failed quality criteria for a supported observation')
        return 'revision'
    if row.get('decision') == 'disputed':
        return 'dispute'
    if row.get('decision') in ('pending', 'unknown') or row.get('heldBy'):
        return 'verify'
    check = row['nextCheck'].casefold()
    files = re.search(r'исходник|исходн\w* (?:код|файл)|примеры|source files', check)
    output = re.search(r'диагност|журнал|вывод|логах|redaction', check)
    if row['id'] in ('SEC-001', 'PRV-002') or re.search(r'секрет|secret', check):
        if files and output:
            return 'secrets'
        if files:
            return 'files'
        if output:
            return 'redaction'
    for name, pattern in HINTS:
        if re.search(pattern, check):
            return name
    return BY_RULE.get(row['id'], 'other')


def context(row, name):
    profile = row.get('profile', {})
    require(isinstance(profile, dict), 'Expected profile object')
    surfaces = set()
    for entry in array(profile.get('entries', [])):
        require(isinstance(entry, dict), 'Expected profile entry')
        operation = text(entry.get('operation', row['target']))
        surface = operation.split()[0]
        surfaces.add(surface if surface in SURFACES else operation)
    if name in ('location', 'other', 'verify', 'dispute', 'revision'):
        return [row['target'], *sorted(row['paths'])]
    if row['scope'] != 'operation':
        return [row['target']]
    return sorted(surfaces)


def priority(row):
    if row.get('decision') in ('pending', 'disputed', 'unknown') or row.get('heldBy'):
        return 'review'
    return row['level'] if row.get('level') in ('must', 'should', 'may') else 'clarify'


def build(data, answers=None):
    require(isinstance(data, dict) and data.get('format') == BACKLOG, 'Expected backlog JSON')
    snapshot = {field: text(data.get(field)) for field in ('project', 'revision', 'digest', 'completion')}
    groups = defaultdict(list)
    questions = array(data.get('questions'))
    for index, row in enumerate(questions):
        require(isinstance(row, dict) and row.get('category') == 'question'
                and row.get('status') in ('PARTIAL', 'UNKNOWN') and 'priority' not in row,
                'Expected unresolved question without action priority')
        for field in ('scope', 'target', 'id', 'source', 'nextCheck'):
            text(row.get(field))
        for field in ('key', 'verification', 'heldBy', 'level'):
            if field in row:
                text(row[field])
        strings(row.get('paths'))
        if 'gapAt' in row:
            from depth import location
            location(row['gapAt'])
        require(row.get('decision', '') in ('', 'pending', 'disputed', 'unknown', 'confirmed'),
                'Invalid question decision')
        name = need(row)
        source = NEEDS[name][0]
        recipient = 'agent' if source in ('review', 'repository') else 'owner'
        if source != 'review' and re.search(r'у владельца|от владельца|ask (?:the )?owner', row['nextCheck'], re.I):
            recipient = 'owner'
        extra = row['nextCheck'] if name == 'other' else row.get('heldBy', '')
        groups[name, recipient, row['scope'], tuple(context(row, name)), extra].append(index)

    requests = []
    for (name, recipient, scope, area, extra), indices in groups.items():
        rows = [deepcopy(questions[i]) for i in indices]
        source, _, ask = NEEDS[name]
        if name == 'location' and any(row['id'] == 'map-source' for row in rows):
            ask = ('Сверьте адреса операций и исключений по разрешённому снимку той же ревизии. '
                   'Проверьте каждый указанный элемент и повторите затронутые задания.')
        if name == 'other':
            ask = 'Сверьте исходный вопрос и уточните, какое свидетельство требуется.'
        rank = min(map(priority, rows), key=ORDER.index)
        key = 'R-' + fingerprint([snapshot, name, recipient, scope, area, extra])[:16]
        requests.append(dict(key=key, priority=rank, sourceType=source, recipient=recipient,
                             scope=scope, context=list(area), evidence=name, ask=ask,
                             rules=sorted({r['id'] for r in rows}), questions=rows, indices=indices))
    requests.sort(key=lambda r: (ORDER.index(r['priority']), -len(r['indices']), r['key']))
    by_source = {}
    for request in requests:
        pair = request['recipient'], request['sourceType']
        group = by_source.setdefault(pair, dict(recipient=pair[0], sourceType=pair[1],
                                                first=request['key'], requestCount=0, questionCount=0))
        group['requestCount'] += 1
        group['questionCount'] += len(request['indices'])
    result=dict(format=FORMAT, **snapshot, questionCount=len(questions),
                summary=list(by_source.values()), requests=requests)
    result['snapshot']=fingerprint([snapshot,questions])
    attach(result,answers)
    return result


def attach(result,answers):
    # A link is evidence to review, not authority to update the original finding.
    refs=defaultdict(list)
    if answers is not None:
        fields(answers,'snapshot materials')
        require(answers['snapshot']==result['snapshot'],'Evidence belongs to another question snapshot')
        for material in array(answers['materials']):
            fields(material,'indices source environment')
            ref=dict(source=text(material['source']),environment=text(material['environment']))
            indices=array(material['indices'])
            require(indices,'Name the covered question indices')
            for index in indices:
                require(type(index) is int and 0<=index<result['questionCount'] and ref not in refs[index],
                        'Unknown or duplicate evidence reference')
                refs[index].append(ref)
    result['withMaterial']=len(refs)
    for request in result['requests']:
        request['materials']=[dict(index=i,refs=refs[i]) for i in request['indices'] if i in refs]
        request['awaiting']=[i for i in request['indices'] if i not in refs]
    for group in result['summary']:
        selection=[r for r in result['requests'] if r['sourceType']==group['sourceType']
                   and r['recipient']==group['recipient']]
        group['awaiting']=sum(len(r['awaiting']) for r in selection)
        group['requests']=[r['key'] for r in selection]
        # One packet per recipient/material, with each independent need shown once.
        group['needs']=list(dict.fromkeys(r['ask'] for r in selection if r['awaiting']))


def summary(data):
    return (f"{data['project']} · {data['revision']} · {data['digest']} · {data['completion']} · "
            f"групп {len(data['requests'])} · вопросов {data['questionCount']} · "
            f"с материалом для сверки {data['withMaterial']}")


def audience(request):
    recipient = 'Агент' if request['recipient'] == 'agent' else 'Владелец'
    return recipient + ' · ' + SOURCES[request['sourceType']]


def counts(group):
    return f"{audience(group)} · запросов {group['requestCount']} · вопросов {group['questionCount']}"


def title(request):
    scope = request['scope']
    return ' · '.join([request['priority'], audience(request), SCOPES.get(scope, scope),
                       *request['context'], request['key']])


def references(request):
    for i, q in zip(request['indices'], request['questions']):
        yield ' · '.join(filter(None, [f"questions[{i}]", q.get('key'), q['id'], q['status'],
                                      q.get('decision'), q.get('heldBy'), q['target'], *q['paths'], q.get('gapAt')])), q


def addresses(indices):
    """Inclusive ranges in the original snapshot, independent of sorted request order."""
    spans = []
    for index in sorted(indices):
        if spans and index == spans[-1][1] + 1:
            spans[-1][1] = index
        else:
            spans.append([index, index])
    return 'questions[' + ','.join(str(a) if a == b else f'{a}–{b}' for a, b in spans) + ']'


def collection_steps(group, by_key):
    """A reference calls for local review. Only unanswered indices need collection."""
    received = []
    pending = defaultdict(list)
    for key in group['requests']:
        request = by_key[key]
        received.extend(row['index'] for row in request['materials'])
        if request['awaiting']:
            pending[request['ask']].extend(request['awaiting'])
    if received:
        yield 'На сверку · ' + addresses(received)
    for ask, indices in pending.items():
        yield 'Без материала · ' + addresses(indices) + ' · ' + ask


INDEX = 'Индексы questions исходного списка с нуля. Диапазоны включают обе границы.'


def brief(data):
    lines=['# Сбор свидетельств', '', literal(summary(data)), '', NOTICE, '',
           'Сначала сверьте уже доступные материалы. Запрашивайте только недостающие сведения.',
           '', 'Срез · '+literal(data['snapshot'])]
    by_key = {r['key']: r for r in data['requests']}
    if data['summary']:
        lines.extend(['', INDEX])
    for group in data['summary']:
        status = 'без материала '+str(group['awaiting']) if group['awaiting'] else 'материалы на сверку'
        lines.extend(['', '## '+audience(group)+' · '+status, ''])
        lines.extend('- '+literal(step) for step in collection_steps(group, by_key))
    return '\n'.join(lines)+'\n'


def materials(request):
    for row in request['materials']:
        for ref in row['refs']:
            yield f"questions[{row['index']}] · {ref['environment']} · {ref['source']}"


def current_step(request):
    if not request['awaiting']:
        return 'Сверьте полученные материалы с каждым исходным вопросом.'
    if request['materials']:
        return 'Без материала · ' + addresses(request['awaiting']) + ' · ' + request['ask']
    return request['ask']


def markdown(data):
    lines = ['# Запросы свидетельств', '', literal(summary(data)), '', NOTICE]
    if data['summary']:
        lines += ['', '## С чего начать', '']
    for group in data['summary']:
        lines.append(f"- {counts(group)} · первый запрос {literal(group['first'])}")
    for request in data['requests']:
        lines += ['', '## ' + literal(title(request)), '', literal(current_step(request)), '']
        lines.extend('- На сверку · '+literal(ref) for ref in materials(request))
        for ref, q in references(request):
            lines.append('- ' + literal(ref) + ' — ' + literal(q['nextCheck']))
    return '\n'.join(lines) + '\n'


def html(data):
    page = [HEAD.replace('Углублённый аудит', 'Запросы свидетельств'),
            mast(), '<h1>Запросы свидетельств</h1>', escape(summary(data)), '</header>',
            f'<p class="notice">{NOTICE}</p>']
    if data['summary']:
        by_key = {r['key']: r for r in data['requests']}
        page.append('<h2>С чего начать</h2><article><p>'+INDEX+'</p>')
        for group in data['summary']:
            page.append(f'<details class="row"><summary>{escape(counts(group))} · '
                        f'Без материала {group["awaiting"]}</summary>')
            page.extend('<p>'+escape(step)+'</p>' for step in collection_steps(group, by_key))
            page.append('<nav>'+''.join(f'<a href="#{key}">{n}</a>'
                       for n,key in enumerate(group['requests'],1))+'</nav></details>')
        page.append('</article>')
    for request in data['requests']:
        page += [f'<article id="{escape(request["key"])}"><div class="meta">', escape(title(request)), '</div>',
                 '<h3>', escape(current_step(request)), '</h3><details><summary>',
                 f"Вопросов · {len(request['indices'])} · ", escape(', '.join(request['rules'])), '</summary>']
        for ref in materials(request):
            page.append('<p>Материал на сверку · '+escape(ref)+'</p>')
        for ref, q in references(request):
            page += ['<div class="row"><b>', escape(ref), '</b><p>', escape(q['nextCheck']),
                     '</p><small>Уже известно · ', escape(q['source']), '</small></div>']
        page.append('</details></article>')
    page.append('<a href="#top">К сводке ↑</a>')
    return ''.join(page) + '</body></html>'
