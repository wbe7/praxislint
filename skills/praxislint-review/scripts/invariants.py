"""Compile evidenced promises into neutral failure questions, independent of stack."""
from collections import Counter, defaultdict
from html import escape
import re

import depth
import flow_sources
from assessment import array, fields, require, strings, text
from discovery import fingerprint

TRAITS = ('rollback','versioned','deadline','bounded','collection','optional','output','validation')
QUESTIONS = (
    ('contract', (), 'Что обещано потребителю? Сверь документацию, реальный код и тест для одной границы. Укажи недостающие источники.'),
    ('compensation', ('rollback',), 'Что можно отменить после новой правки? Проследи владение результатом до последней записи и повтор отмены.'),
    ('stale', ('versioned','concurrent'), 'Останови первую попытку между чтением и записью. Заверши следующую. Что изменит старый результат или ошибка?'),
    ('expiry', ('deadline',), 'Сравни последнюю проверку срока с реальным окончанием действия. Учти зависание внутри одного шага.'),
    ('boundary', ('bounded','batch'), 'Сравни ноль, предел и предел плюс один. Кто продолжит работу и как отличит неполный результат от успеха?'),
    ('membership', ('collection',), 'Сравни отсутствие элемента, пустую выборку и неполное чтение. Как меняются область действия, история и стоимость чтения при росте?'),
    ('missing-value', ('optional',), 'Что произойдёт, если данные исчезли, повреждены или пришли только частично? Проверь ранее сохранённое значение и значение по умолчанию.'),
    ('consumer', ('output',), 'Проследи результат и диагностику до вызывающего. Сравни отказ вывода до и после эффекта.'),
    ('input-domain', ('validation',), 'Сравни весь допустимый диапазон контракта с реализацией, включая вложенные значения и неизвестные поля.'),
    ('acknowledgement', ('effect','handoff','queue','durable'), 'Сопоставь эффект, его фиксацию и подтверждение. Что произойдёт при отказе между ними? Проверь всю последовательность до следующего чтения.'),
)


def questions(flow):
    kinds=set(flow['traits'])
    return [dict(id=key,question=q) for key,when,q in QUESTIONS if not when or kinds.intersection(when)]


def validate(card,paths,traits,bounds=None,questions=None):
    require(isinstance(card,dict),'Expected invariant object')
    keys=strings(card.get('paths'))
    require(keys and keys==card['paths'] and set(keys)<=set(paths),'Unknown invariant path')
    if 'resolves' in card:
        resolved=strings(card['resolves'])
        require(questions and len(keys)==1 and resolved
                and set(resolved)<={text(q) for q in questions.get(keys[0],[])}, 'Unknown invariant question')
    if 'simple' in card:
        fields(card,'paths at simple','resolves')
        text(card['simple'])
    elif 'unknown' in card:
        fields(card,'paths unknown')
        text(card['unknown'])
        return
    else:
        fields(card,'paths at promise risk reason effect traits evidence','resolves')
        for key in ('promise','reason','effect'):
            text(card[key])
        require(card['risk'] in ('low','medium','high'),'Expected justified risk')
        flags=strings(card['traits'])
        require(flags==card['traits'] and set(flags)<=set(traits),'Invalid invariant traits')
        seen=set()
        for row in array(card['evidence']):
            fields(row,'kind at')
            require(row['kind'] in ('docs','test','code'),'Unknown evidence type')
            depth.location(row['at'],bounds)
            require(row['at']!=card['at'] and row['at'] not in seen,'Duplicate evidence')
            seen.add(row['at'])
    depth.location(card['at'],bounds)


def entry_source(path, unit_sizes):
    """A declaration can locate one registration, never an entire group."""
    source = path.get('source')
    declared = path.get('context', {}).get('source')
    if not source:
        return declared or path['path']
    if not declared or ':' in source or unit_sizes[path['unit']] != 1:
        return source
    # Discovery emits bare filenames and zero-based command catalog pointers.
    name = re.sub(r'(?<=\.json)#/(?:0|[1-9][0-9]*)\Z', '', source)
    addresses = list(flow_sources.declaration_addresses(declared))
    if len(addresses) == 1 and addresses[0] and addresses[0][0] == name:
        return declared
    return source


def operation(card,paths,critical):
    """Build one flow per promise. A shared entry can have several promises."""
    evidence=sorted(card['evidence'],key=lambda row:(row['kind'],row['at']))
    unit_sizes=Counter(p['unit'] for p in paths.values())
    sources=sorted(entry_source(paths[key], unit_sizes) for key in card['paths'])
    # A space after a comma belongs to the separator. Give such paths their
    # own stage if more than one would need the first position.
    if not any(s.startswith(' ') for s in sources[1:]):
        sources=[', '.join(sources)]
    stages=[dict(name='Вход' if i==1 else f'Вход {i}', source=s)
            for i,s in enumerate(sources,1)]
    stages.append(dict(name='Результат',source=card['at']))
    high=any(k in critical or paths[k]['risk']=='high' for k in card['paths'])
    flow=dict(paths=sorted(card['paths']),name=card['promise'],effect=card['effect'],
              source=card['at'],traits=sorted(card['traits']),reason=card['reason'],
              risk='high' if high else card['risk'],evidence=evidence,stages=stages)
    flow['id']='inv-'+fingerprint(flow)[:20]
    return flow


def review(state):
    """Missing scope remains open. A low-impact disposition never hides a promise."""
    paths=state['depthPlan']['targets']
    assigned={k for f in state.get('flows',{}).get('flows',[]) for k in f['paths']}
    simple=defaultdict(list)
    unknown=defaultdict(list)
    for item in state['history']:
        for card in item['reply'].get('invariants',[]):
            if 'simple' in card or 'unknown' in card:
                for key in card['paths']:
                    if 'simple' in card:
                        simple[key].append(card)
                    else:
                        unknown[key].append(dict(card,unknown=text(card['unknown'])))
        for card in item['reply'].get('invariants',[]):
            if 'resolves' in card:
                key=card['paths'][0]
                resolved=set(strings(card['resolves']))
                left=[c for c in unknown[key] if c['unknown'] not in resolved]
                if left:
                    unknown[key]=left
                else:
                    del unknown[key]
    excluded=sorted(simple.keys()-assigned-set(state['critical'])-unknown.keys())
    return dict(assigned=sorted(assigned),simple=excluded,reasons=dict(simple),unknown=dict(unknown),
                open=sorted((paths.keys()-assigned-set(excluded)) | unknown.keys()))


def section(data):
    lines=['<details class="block"><summary>Гарантии по входам · с операцией '
           f'{len(data["assigned"])} · простых {len(data["simple"])} · без решения {len(data["open"])}</summary>']
    for key in data['open']+data['simple']:
        notes=[c['simple']+' · '+c['at'] for c in data['reasons'].get(key,[])]
        notes.extend(c['unknown'] for c in data['unknown'].get(key,[]))
        lines.append(f'<p>{escape(key)} · {escape(" · ".join(notes) or "Уточнить гарантию и последствия")}</p>')
    return ''.join(lines)+'</details>'


def needs_handoff_check(flow):
    """The next decision depends on a transfer or repeating an effect."""
    traits=set(flow['traits'])
    return 'handoff' in traits or ('retry' in traits and bool(
        traits & {'effect','durable','destructive','queue','artifact'}))


def guidance(flow):
    """Portable review prompts. Keep the frozen scenario list backward compatible."""
    traits=set(flow['traits'])
    hints=['Сверь результат у потребителя с реализацией, руководством и тестами. '
           'Найди проверку всей последовательности, включая следующий вызов. '
           'Отдельные тесты шагов не доказывают их совместимость.',
           'Попытайся опровергнуть предположение. Для каждого независимого последствия '
           'задай минимальную правку, проверку до и после и соседний штатный случай.']
    if traits & {'effect','handoff','queue','durable','retry','remote'}:
        hints.append('Проследи границу принятия, подтверждение и повторное чтение на обеих сторонах. '
                     'Различай отказ до эффекта, неизвестный исход и позднее сообщение.')
    if needs_handoff_check(flow):
        hints.append('Какой результат создан и сохранён? Что видит потребитель и по какому признаку? '
                     'Какое действие он вправе выполнить дальше? Проверь, не скрывает ли один сигнал '
                     'разные исходы, требующие разных действий. Сошлись на обе стороны границы '
                     'и проверь защиту или соседний штатный случай.')
    if traits & {'stream','deadline','remote','scheduled'}:
        hints.append('Разбери зависание на каждом этапе, включая обработку ошибок и завершение. '
                     'Кто остановит ожидание и сколько работы останется?')
    if traits & {'collection','batch','bounded','artifact'}:
        hints.append('Сравни набор до и после записи, повторное вычисление, рост за много запусков '
                     'и стоимость чтения одной записи в большом наборе.')
    if traits & {'rollback','concurrent','versioned'}:
        hints.append('Проверь владельца перед последней записью, позднюю ошибку и отмену. '
                     'Что увидит вызывающий при смене версии во время операции?')
    return hints
