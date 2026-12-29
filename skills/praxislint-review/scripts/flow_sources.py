"""Address coverage for business operations. Derived from the saved index, never the worktree."""
from collections import defaultdict
import re

from assessment import array, fields, require, strings, text
import evidence


# The first item starts with a local address. An explanation can follow the
# coordinates. Never fall back to a basename or a path suffix in that explanation.
LINE = re.compile(r'([1-9][0-9]{0,7})(?:[-–]([1-9][0-9]{0,7}))?(?=$|\s|[.](?:\s|$))')
JOIN = re.compile(r'^(?:и|and)\s+')
# Only a delimiter can consume leading spaces. The first path is literal.
SEPARATOR = re.compile(r'[,;]\s*')
# A bare filename can be a valid address. Times and duration labels in
# trailing prose are not file coordinates. Keep malformed paths visible too.
CITATION = re.compile(
    r'://|[^\s#]#L?[0-9]'                           # external or alternate notation
    r'|(?<![\w+()-])(?=[\w+()-]*[^\W\d])'          # a name, excluding clocks
    r'[\w+()-]+:L?[0-9]+(?!\w)'                    # label:30s is a duration
    r'|[./][^\s:#]{1,320}:[^\s]')                  # path with a malformed line
FILENAME = re.compile(r'\.[^\W\d][\w-]*[:#]')
DANGLING = re.compile(r'[-–](?:\s*[0-9]+)?[.!?]?$')


def looks_like_address(item, bounds, *, prose=False):
    prefix, colon, _ = item.partition(':')
    return bool(CITATION.search(item) or (colon and (
        prefix in bounds or JOIN.sub('', prefix) in bounds or
        (not prose and FILENAME.search(prefix+colon)))))


REVIEW_SEPARATOR = re.compile(r'[,;·\n]\s*')


def addresses(value, bounds, *, review=False, binding=False, previous=False):
    """Yield a range or None per item. Commas in a trailing note are prose."""
    note = False
    separator = REVIEW_SEPARATOR if review else SEPARATOR
    for item in separator.split(value):
        if review and item[:1].isspace():
            continue
        if note and not looks_like_address(item, bounds):
            continue
        note = False
        while True:
            path, _, suffix = item.partition(':')
            if review and not previous and (path.isdecimal() or
                    re.search(r'\s[0-9]{1,2}$', path) and re.match(r'[0-9]{2}\b', suffix)):
                # A bare clock or a time at the end of a label cannot prove
                # a file coordinate in an observation without an index.
                note = True
                break
            m = LINE.match(suffix) if evidence.safe_path(path) else None
            if not m:
                yield None
                if review:
                    # A suffix inside a malformed location is not proof.
                    note = not previous
                    break
                # A broken first line must not hide the following address.
                _, _, rest = suffix.partition(' ')
                if looks_like_address(rest, bounds):
                    item = JOIN.sub('', rest.strip())
                    continue
                break
            first, last = int(m[1]), int(m[2] or m[1])
            tail = suffix[m.end():].strip()
            # A spaced dash followed immediately by a number may be an
            # unfinished range. Do not authorize a task on that reading.
            ambiguous = binding and re.match(r'[-–—]\s*[0-9]', tail)
            if first > last or DANGLING.fullmatch(tail) or ambiguous:
                yield None
                if review:
                    break
            else:
                yield path, first, last
            if not looks_like_address(tail, bounds):
                note = bool(tail)
                break
            # Never strip arbitrary prose just to match an indexed basename.
            item = tail if tail.partition(':')[0] in bounds else JOIN.sub('', tail)


def coordinate_issue(address, bounds):
    """Return diagnostics without revealing paths, links or surrounding prose."""
    if address is None:
        return dict(reason='format')
    path, _, end = address
    if path not in bounds:
        return dict(reason='unindexed')
    if end > bounds[path]:
        return dict(reason='outside', limit=bounds[path], end=end)
    return None


def declaration_addresses(value):
    """Map declarations have explicit separators and a single unambiguous range.

    Unlike a narrative scenario result, a map is prepared before the index
    exists. Never guess a path from a note or a partial set of known files.
    Preserve the initial filename including leading spaces. Whitespace after
    a comma or semicolon belongs to the separator.
    """
    for item in re.split(r'[,;][ \t]*', value):
        path, _, suffix = item.partition(':')
        match = LINE.match(suffix) if evidence.safe_path(path) else None
        if not match:
            yield None
            continue
        first, last = int(match[1]), int(match[2] or match[1])
        tail = suffix[match.end():]
        # Accept only plain words as an optional label. A number or
        # punctuation could complete a malformed range or a second reference.
        if first > last or not all(c.isalpha() or c == ' ' for c in tail):
            yield None
        else:
            yield path, first, last


def declarations(plan):
    """One source per declared operation or exclusion, independent of path count."""
    for kind, rows in (('operation', plan['audit']['operations']), ('exclusion', plan.get('excluded', []))):
        for number, row in enumerate(rows, 1):
            if 'source' in row:
                yield f'{kind}/{number}/source', row['source']


def check_declarations(plan, bounds):
    gaps = []
    total = 0
    for key, value in declarations(plan):
        for index, address in enumerate(declaration_addresses(value), 1):
            total += 1
            issue = coordinate_issue(address, bounds)
            if issue:
                gaps.append(dict(key=f'{key}/{index}', **issue))
    return dict(total=total, open=gaps)


def check_map(document, bounds, results=(), checks=()):
    """Measure individual addresses, using only effective results after projection."""
    gaps = []
    total = 0

    def check(flow, field, value):
        nonlocal total
        for index, address in enumerate(addresses(value, bounds), 1):
            total += 1
            issue = coordinate_issue(address, bounds)
            if issue:
                gaps.append(dict(flow=flow, field=field, index=index,
                                 key=f'{flow}/location/{field}/{index}', **issue))

    for flow in document['flows']:
        key = flow['id']
        check(key, 'source', flow['source'])
        for i, stage in enumerate(flow['stages'], 1):
            check(key, f'stage/{i}', stage['source'])
        for cycle in flow.get('cycles', []):
            for phase, step in cycle['steps'].items():
                if 'excluded' in step:
                    check(key, f"cycle/{cycle['id']}/{phase}", step['source'])
        for i, row in enumerate(flow.get('evidence', []), 1):
            check(key, f'evidence/{i}', row['at'])

    sources = {r['key']: r['source'] for r in checks}
    seen = set()
    for result in results:
        if not result['refs']:
            continue  # An unanswered standalone question has its own recovery path.
        key = result['flow']
        check(key, 'case/'+result['case'], result['source'])
        # Comparison notes can describe a search boundary without citing
        # a file. Check explicit addresses without requiring a made-up one.
        for kind, note in result.get('comparison', {}).items():
            if any(looks_like_address(part, bounds, prose=True)
                   for part in SEPARATOR.split(note)):
                check(key, 'comparison/'+kind, note)
        for ref in result['refs']:
            if (key, ref) not in seen:
                seen.add((key, ref))
                check(key, 'check/'+ref, sources[ref])
    return dict(total=total, open=gaps)


def annotate(results, issues):
    """Keep original evidence. A shared check can affect more than one result."""
    pending = defaultdict(list)
    for item in issues:
        field = item['field']
        if field.startswith('cycle/'):
            continue  # An exclusion belongs to the phase, not to unrelated scenarios.
        if field.startswith('comparison/'):
            field = 'case/contract'
        where = field if field.startswith(('check/', 'case/')) else 'map'
        pending[item['flow'], where].append(item['key'])
    for r in results:
        where = ['map', 'case/'+r['case'], *('check/'+k for k in r['refs'])]
        keys = [k for part in dict.fromkeys(where) for k in pending.get((r['flow'], part), ())]
        if keys:
            r.update(sourceIssues=keys, open=True)
            if r['status'] == 'PASS':
                r.update(reportedStatus='PASS', status='PARTIAL')


def guidance(row):
    reason = row['reason']
    if reason == 'outside':
        why = f"Строка {row['end']} за границей файла. Строк в индексе — {row['limit']}."
    elif reason == 'unindexed':
        why = 'Файла нет в индексе. Сверьте ревизию, фильтры и доступность файла.'
    else:
        why = 'Не удалось проверить адрес. Укажите файл:строку или диапазон в этом снимке.'
    if row['field'].startswith(('case/', 'check/', 'comparison/')):
        action = 'Повторите ответ из сохранения до задания сценария.'
    else:
        action = 'Исправьте карту до её подключения и повторите затронутые задания.'
    if reason == 'unindexed':
        action += ' Если нужен --support, заново постройте индекс с разрешённым файлом.'
    return f"Ссылка №{row['index']}. {why} {action}"


def affected(scenario):
    by_issue = defaultdict(set)
    for result in array(scenario.get('results', [])):
        require(isinstance(result, dict), 'Expected a scenario result')
        # A check covering multiple paths can appear once per path.
        issues = strings(result.get('sourceIssues', []))
        if issues:
            refs = {text(ref) for ref in array(result.get('refs'))}
            for key in issues:
                by_issue[key].update(refs)
    return by_issue


def declaration_guidance(row):
    reason = row['reason']
    if reason == 'outside':
        why = f"Указана строка {row['end']}, в файле строк {row['limit']}."
    elif reason == 'unindexed':
        why = 'Не удалось прочесть файл в разрешённой части снимка. Сверьте путь и ограничения.'
    else:
        why = 'Нужен точный адрес вида путь:строка.'
    return why + ' Сверьте основание на той же ревизии. После правки карты повторите запуск.'


def declaration_questions(report):
    inventory = report.get('inventoryCheck')
    if inventory is None:
        return
    require(isinstance(inventory, dict), 'Invalid inventory check')
    if 'mapSources' not in inventory:
        return
    coverage = inventory['mapSources']
    fields(coverage, 'total open')
    require(type(coverage['total']) is int and coverage['total'] >= len(array(coverage['open'])),
            'Invalid source count')
    keys = set()
    for row in coverage['open']:
        fields(row, 'key reason', 'limit end')
        key = text(row['key'])
        require(re.fullmatch(r'(operation|exclusion)/[1-9][0-9]*/source/[1-9][0-9]*', key)
                and key not in keys and row['reason'] in ('outside', 'unindexed', 'format'),
                'Invalid or duplicate map source')
        keys.add(key)
        if row['reason'] == 'outside':
            require(type(row.get('limit')) is int and type(row.get('end')) is int
                    and 0 <= row['limit'] < row['end'], 'Invalid map source bounds')
        yield dict(id='map-source', key='map/'+key, scope='operation', category='question',
                   target=key, status='UNKNOWN', paths=[], source=key, nextCheck=declaration_guidance(row))


def questions(report, operations):
    coverage = report.get('flowSources')
    if coverage is None:
        return
    fields(coverage, 'total open')
    require(type(coverage['total']) is int and coverage['total'] >= len(array(coverage['open'])),
            'Invalid address count')
    affected_checks = affected(report.get('scenarioCoverage', {}))
    keys = set()
    for row in array(coverage['open']):
        fields(row, 'flow field index key reason', 'limit end')
        flow_id = text(row['flow'])
        field = text(row['field'])
        require(flow_id in operations and type(row['index']) is int and row['index'] > 0
                and row['reason'] in ('outside', 'unindexed', 'format'),
                'Invalid unresolved flow address')
        if row['reason'] == 'outside':
            require(type(row.get('limit')) is int and type(row.get('end')) is int
                    and 0 <= row['limit'] < row['end'], 'Invalid line bounds')
        label = 'location/'+field+'/'+str(row['index'])
        key = flow_id+'/'+label
        require(row['key'] == key and key not in keys, 'Invalid or duplicate address key')
        keys.add(key)
        flow = operations[flow_id]
        yield dict(id=label, key=key, flow=flow_id, scope='operation', category='question',
                   target=text(flow.get('name')), status='UNKNOWN', paths=strings(flow.get('paths')),
                   source=key, nextCheck=guidance(row), evidenceKeys=sorted(affected_checks[key]))


def hold_unverified(items, scenario):
    refs = {ref for checks in affected(scenario).values() for ref in checks}
    if refs:
        for item in items:
            if any(row.get('key') in refs for row in item['evidence']):
                item['readyForHandoff'] = False
                item['handoffBlockers'].append('Проверьте ссылки сценария и связанных проверок')
