"""Собрать два автономных навыка из проверенного каталога."""
import argparse
from collections import defaultdict
import hashlib
from pathlib import Path, PurePosixPath
import re
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZipInfo

from praxislint import CASE_FIELDS, CASE_TITLES, guidance, ROOT, CAT, LEVELS, PRODUCT_VERSION, VERSION, digest, expand_events, load


INIT = 'praxislint-init'
REVIEW = 'praxislint-review'
POLICY = 'agents/openai.yaml'
RUNTIME = ('brief.py','review_status.py','brief_view.py','brief.css','logo.svg','logo-dark.svg','drift.py','expected.py','quick.py','discovery.py','registrations.py','manifest_commands.py','assessment.py','praxislint.py','deep_audit.py','waves.py','runner.py','audit.py','audit_view.py','program.py','evidence.py','backlog.py','flows.py','flow_sources.py','activity.py','lifecycle.py','guarantees.py','evidence_requests.py','survey.py','depth.py','invariants.py','recheck.py','chains.py','revise.py','locate.py','handoff.py','continuity.py','roadmap.py')
EXTRA = ('guidance.tsv','rules.tsv','sources.tsv','examples.json')
REVIEW_GUIDES = ('standard.md','advanced.md','factors.md','expected.md','brief.md','drift.md','quick.md','deep.md','waves.md','audit.md','program.md','evidence.md','backlog.md','flows.md','activity.md','guarantees.md','requests.md','revise.md','matching.md','roadmap.md','review-status.md')
COMMON = ('profile.md', 'routing.md', 'report.md')
TABLES = ('ids.tsv', 'facts.tsv', 'events.tsv', 'mapping.tsv','scopes.tsv')


def skill_digest(skill, items):
    """Hash executable guidance and generated references before indexing."""
    digest_obj = hashlib.sha256()
    for name, data in sorted(items.items()):
        if name.startswith(skill + '/') and name != skill + '/references/index.md':
            digest_obj.update(name.encode() + b'\0' + data + b'\0')
    return digest_obj.hexdigest()


def references(sources, rules, skill):
    heading = '**{}**' if skill == INIT else '## {}'
    guide = guidance(rules)
    areas = defaultdict(list)
    facts, events = defaultdict(list), defaultdict(list)
    for row in rules:
        key = row['id']
        areas[key.split('-')[0]].append(row)
        for fact in sorted(set(re.findall('[a-z0-9]+|[*]', ' '.join(row[k] for k in LEVELS)))):
            facts[fact].append(key)
        for event in row['events'].split(','):
            events[event].append(key)

    index = [f'# PraxisLint {PRODUCT_VERSION} · Каталог {VERSION} · {len(rules)} ID · {digest()}',
             '[Уровни](policy.md) · [Условия](profile.md) · [Замены ID](mapping.tsv)',
             'Ищи по фактам и событиям во всех разделах. Учитывай также * (всегда) '
             'и - (без ограничения события). Для неизвестных проверь возможные варианты. '
             'Совпадение ключа даёт кандидата. Полное условие смотри по префиксу ID.',
             '## Разделы']
    for area, rows in areas.items():
        index.append(f"- [{area} · {rows[0]['area']}]({area}.md)")
    for event in list(events):
        if event == '-':
            continue
        for implied in expand_events([event]) - {event}:
            events[event].extend(k for k in events[implied] if k not in events[event])
    for title, lookup in [('Факты', facts), ('События', events)]:
        index.append('## ' + title)
        index.extend(f"- `{key}` " + " ".join(lookup[key]) for key in sorted(lookup))
    yield 'index.md', ('\n'.join(index) + '\n').encode()

    for area, rows in areas.items():
        text = ['# ' + rows[0]['area']]
        for row in rows:
            text.append(heading.format(row['id']))
            levels = [f"{k.upper()} `{row[k]}`" for k in LEVELS if row[k] != '-']
            text.append(' · '.join([row['kind'], f"События `{row['events']}`", *levels]))
            text.extend([row['requirement'], row['check']])
            text.append('Масштаб · '+', '.join(row['scopes'])+' · '+row['focus'])
            for field,label in zip(CASE_FIELDS,CASE_TITLES):
                example = guide[row['id']][field]
                if example is not None:
                    text.append('**'+label+'** · '+example)
            links = []
            for key in row['sources'].split(','):
                title, url = sources[key]
                links.append(title if url == '-' else f'[{title}]({url})')
            text.append(' · '.join(links))
        if area == 'DEL':
            text.append('[Обязательный ресурс / Required resource](profile.md)')
            if skill == REVIEW:
                text.append('[Повторная приёмка поставки / Rechecking a delivery](drift.md)')
        yield area + '.md', ('\n\n'.join(text) + '\n').encode()


def _files():
    _, sources, rules, _ = load()
    for skill in (INIT, REVIEW):
        base = ROOT / 'skill-templates' / skill
        yield skill + '/SKILL.md', (base / 'SKILL.md.in').read_bytes()
        if skill == REVIEW:
            for name in RUNTIME:
                source = base / 'scripts' if name == 'runner.py' else ROOT
                yield skill + '/scripts/' + name, (source / name).read_bytes()
            for name in EXTRA:
                yield skill + '/references/' + name, (CAT / name).read_bytes()
            for name in REVIEW_GUIDES:
                yield skill + '/references/' + name, (ROOT / 'docs' / name).read_bytes()
        if skill == INIT:
            yield skill + '/' + POLICY, (base / POLICY).read_bytes()
        yield skill + '/LICENSE', (ROOT / 'LICENSE').read_bytes()
        ref = skill + '/references/'
        yield ref + 'policy.md', (ROOT / 'skill-templates/policy.md').read_bytes()
        for name in TABLES:
            yield ref + name, (CAT / name).read_bytes()
        for name in COMMON:
            yield ref + name, (ROOT / 'docs' / name).read_bytes()
        for name, data in references(sources, rules, skill):
            yield ref + name, data


def files():
    items = {}
    for name, data in _files():
        if name in items:
            raise ValueError(f'Duplicate archive entry: {name}')
        items[name] = data
    for skill in (INIT, REVIEW):
        index = skill + '/references/index.md'
        heading, body = items[index].split(b'\n', 1)
        items[index] = heading + f'\nSkill SHA-256 · {skill_digest(skill, items)}\n'.encode() + body
    yield from items.items()


def validate(items):
    """Проверка распакованного состава и ссылок в пределах каждого навыка."""
    _, _, rules, _ = load()
    areas = {row['id'].split('-')[0] + '.md' for row in rules}
    required = {'references/' + n for n in (*TABLES, *COMMON, 'policy.md', 'index.md', *areas)}
    expected = {skill + '/' + n for skill in (INIT, REVIEW)
                for n in required | {'SKILL.md', 'LICENSE'}}
    expected.add(INIT + '/' + POLICY)
    expected.update(REVIEW + '/scripts/' + name for name in RUNTIME)
    expected.update(REVIEW + '/references/' + name for name in (*EXTRA, *REVIEW_GUIDES))
    if expected != items.keys():
        raise ValueError(f'Состав архива: {sorted(expected ^ items.keys())}')
    for skill in (INIT, REVIEW):
        entry = items[skill + '/SKILL.md'].decode()
        if not re.match(rf'---\nname: {skill}\ndescription: \S[^\n]*\n---\n\s*\S', entry):
            raise ValueError(skill + '/SKILL.md')
        for link in ('policy.md', 'profile.md', 'facts.tsv', 'events.tsv', 'routing.md', 'index.md'):
            if f'](references/{link})' not in entry:
                raise ValueError(f'{skill}/SKILL.md → {link}')
        index = items[skill + '/references/index.md'].decode()
        if f'Skill SHA-256 · {skill_digest(skill, items)}' not in index.splitlines():
            raise ValueError(f'{skill}: неверный хеш навыка')
        if digest() not in index or any(f']({area})' not in index for area in areas):
            raise ValueError(f'{skill}/references/index.md')
    if items[INIT + '/' + POLICY].decode().splitlines() != [
            'policy:', '  allow_implicit_invocation: false']:
        raise ValueError(POLICY)
    for name, data in items.items():
        if not data.strip():
            raise ValueError(name)
        if name.endswith('.md'):
            for link in re.findall(r'\]\(([^)]*)\)', data.decode()):
                if link.startswith('https://'):
                    continue
                target = str(PurePosixPath(name).parent / link)
                if target not in items or not target.startswith(name.split('/')[0] + '/'):
                    raise ValueError(f'{name} → {link}')


def verify(path, expected):
    with ZipFile(path) as archive:
        if archive.namelist() != sorted(expected) or archive.testzip() is not None:
            raise ValueError('Повреждён архив')
        actual = {name: archive.read(name) for name in archive.namelist()}
        if actual != expected:
            raise ValueError('Содержимое архива изменилось')
        validate(actual)


def build(output=Path('praxislint-skills.zip')):
    output = Path(output)
    manifest = {}
    for name, data in files():
        if name in manifest:
            raise ValueError(name)
        manifest[name] = data
    validate(manifest)
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        with ZipFile(staged, 'w') as archive:
            for name, data in sorted(manifest.items()):
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        verify(staged, manifest)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


def check_tree(root, expected, *, sync=False):
    """Compare the public Git skills with the ZIP inputs. Never prune foreign files."""
    if root.is_symlink():
        raise ValueError(f'Unexpected link: {root}')
    found = set()
    for path in root.rglob('*'):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f'Unexpected entry: {path}')
        if path.is_file():
            found.add(path.relative_to(root).as_posix())
    extra = found - expected.keys()
    if extra:
        raise ValueError(f'Unexpected files in skills/: {sorted(extra)}')
    for name, data in expected.items():
        path = root / name
        if name in found and path.read_bytes() == data:
            continue
        if not sync:
            raise ValueError(f'Stale skills/{name}. Run python bundle.py --sync')
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--sync', action='store_true', help='Regenerate skills/ from the ZIP')
    mode.add_argument('--check', action='store_true', help='Require skills/ to match the ZIP')
    args = parser.parse_args()
    build()
    if args.check or args.sync:
        with ZipFile('praxislint-skills.zip') as archive:
            check_tree(ROOT / 'skills', {n: archive.read(n) for n in archive.namelist()},
                       sync=args.sync)
