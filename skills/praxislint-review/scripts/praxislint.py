"""PraxisLint. Select by declared needs, then assess independent evidence."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
CAT = ROOT / 'catalog'
PRODUCT_VERSION = '0.9.12'
VERSION = '0.2'  # Catalog edition, part of the digest and ID history.
LEVELS = ('must', 'should', 'may')
KINDS = ('product', 'change', 'agent', 'maturity')
FIELDS = ['id', 'area', *LEVELS, 'requirement', 'check', 'sources', 'kind', 'events']


def strict_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate key: {key}')
            result[key] = value
        return result
    def reject(value):
        raise ValueError(f'Invalid JSON constant: {value}')
    return json.loads(text, object_pairs_hook=unique, parse_constant=reject)


def mapping(name):
    values = {}
    for line in (CAT / name).read_text(encoding='utf8').splitlines():
        key, text, extra = line.split('\t')
        if not key or key in values or not text.strip() or not extra.strip():
            raise ValueError(f'{name}: {key}')
        values[key] = [text, extra]
    if not values:
        raise ValueError(f'Empty {name}')
    return values


def replacements():
    return {k: v[0].split(',') for k, v in mapping('mapping.tsv').items()}


def digest():
    h = hashlib.sha256(VERSION.encode())
    for name in ['ids.tsv', 'events.tsv', 'facts.tsv', 'mapping.tsv', 'rules.tsv', 'sources.tsv', 'examples.json', 'scopes.tsv']:
        h.update(name.encode() + b'\x00' + (CAT / name).read_text(encoding='utf8').encode() + b'\x00')
    return h.hexdigest()


SCOPES = ('repository','system','component','operation','deployment','change','process')


def scope_index(ids):
    rows = mapping('scopes.tsv')
    if rows.pop('id',None) != ['scopes','focus'] or list(rows) != ids:
        raise ValueError('Expected ordered scope annotations for every rule')
    for key,(names,_) in rows.items():
        parts = names.split(',')
        if len(parts)!=len(set(parts)) or set(parts)-set(SCOPES):
            raise ValueError(f'Invalid scopes: {key}')
    return rows


def load():
    facts, sources, events = [mapping(n + '.tsv') for n in ('facts', 'sources', 'events')]
    if any(not re.fullmatch('[a-z][a-z0-9]*', k) for k in facts):
        raise ValueError('Invalid fact name')
    if any(not re.fullmatch(r'[a-z]+\.[a-z]+', k) for k in events):
        raise ValueError('Invalid event')
    for k, (_, url) in sources.items():
        if not (url.startswith('https://') or (k == 'local' and url == '-')):
            raise ValueError(f'Source: {k}')
    examples = strict_json((CAT / 'examples.json').read_text(encoding='utf8'))
    if not isinstance(examples, dict) or not examples:
        raise ValueError('Expected example map')
    for name, keys in examples.items():
        if (not name.strip() or name in ('custom','Весь каталог','Нет данных','__proto__','constructor')
                or not isinstance(keys, list) or not all(isinstance(k,str) for k in keys)
                or len(keys) != len(set(keys)) or set(keys) - facts.keys()):
            raise ValueError(f'Invalid example: {name}')
    with (CAT / 'rules.tsv').open(encoding='utf8', newline='') as f:
        reader = csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        if reader.fieldnames != FIELDS:
            raise ValueError('Unexpected rule columns')
        rules = list(reader)
    ids, areas, prefixes = set(), {}, {}
    for r in rules:
        if None in r or not all(v and v.strip() for v in r.values()):
            raise ValueError('Missing or extra rule fields')
        key, area = r['id'], r['area']
        if key in ids or not re.fullmatch(r'[A-Z]+-\d{3}', key):
            raise ValueError(key)
        ids.add(key)
        prefix = key.split('-')[0]
        if areas.setdefault(prefix, area) != area or prefixes.setdefault(area, prefix) != prefix:
            raise ValueError(f'Inconsistent area: {key}')
        if r['kind'] not in KINDS or set(r['sources'].split(',')) - sources.keys():
            raise ValueError(key)
        if r['events'] == '-':
            if r['kind'] == 'change':
                raise ValueError(f'Missing event: {key}')
        elif set(r['events'].split(',')) - events.keys():
            raise ValueError(f'Unknown events: {key} {r["events"]}')
        if all(r[l] == '-' for l in LEVELS):
            raise ValueError(key)
        for level in LEVELS:
            expr = r[level]
            if expr not in ('-', '*') and set(re.split('[+,]', expr)) - facts.keys():
                raise ValueError(f'{key}: {expr}')
    for key, targets in replacements().items():
        if key not in ids or set(targets) - ids or len(targets) != len(set(targets)):
            raise ValueError(f'Invalid replacement: {key}')
    known = mapping('ids.tsv')
    legacy = replacements()
    if (set(known) != ids or any(v[0] not in ('0.1', VERSION) or v[1] != 'active'
                                 for v in known.values())
            or {k for k,v in known.items() if v[0] == '0.1'} != set(legacy)):
        raise ValueError('Update catalog/ids.tsv and document changes to published IDs')
    annotations = scope_index([row['id'] for row in rules])
    for row in rules:
        names,row['focus'] = annotations[row['id']]
        row['scopes'] = names.split(',')
    return facts, sources, rules, examples


def evaluate(rule, profile, *, include_redundant=False, bound=False):
    """Return the guaranteed floor, strongest possible level and unresolved facts."""
    if bound:
        # A scoped obligation changes the force, never the domain. Flatten
        # before evaluating so questions about escalation disappear too.
        rule = dict(must=','.join(rule[k] for k in LEVELS if rule[k]!='-') or '-',
                    should='-', may='-')
    possible = None
    questions = set()
    alternatives = []
    for level in LEVELS:
        if rule[level] == '-':
            continue
        pending = []
        for term in rule[level].split(','):
            keys = [] if term == '*' else term.split('+')
            if any(profile.get(k) is False for k in keys):
                continue
            missing = {k for k in keys if profile.get(k) is None}
            if not missing:
                return dict(level=level, ceiling=possible or level, unknown=sorted(questions))
            pending.append(frozenset(missing))
        # A subset already guarantees this or a stricter level. Extra facts in
        # that branch cannot change the decision, even after other answers.
        for clause in sorted(pending,key=len):
            if include_redundant or not any(prev <= clause for prev in alternatives):
                alternatives.append(clause)
                questions.update(clause)
                possible = possible or level
    return dict(level='unknown' if possible else 'na', ceiling=possible or 'na',
                unknown=sorted(questions))


def validate_profile(profile, facts):
    if not isinstance(profile, dict) or set(profile) - facts.keys():
        raise ValueError('Expected known fact names')
    if any(v is not None and type(v) is not bool for v in profile.values()):
        raise ValueError('Fact values must be true, false or null')


def expand_events(events):
    if not isinstance(events, list) or not all(isinstance(e, str) for e in events):
        raise ValueError('Expected a list of events')
    keys = set(events)
    if keys - mapping('events.tsv').keys():
        raise ValueError('Unknown event')
    if 'api.breaking' in keys:
        keys.add('api.changed')
    if 'ci.gate' in keys:
        keys.add('ci.changed')
    return keys


def select(profile, area=None, kind=None, events=None):
    """Legacy flat projection. No event filter means all potential events."""
    facts, _, rules, _ = load()
    validate_profile(profile, facts)
    if area is not None and area not in {r['id'].split('-')[0] for r in rules}:
        raise ValueError('Unknown area')
    if kind is not None and kind not in KINDS:
        raise ValueError('Unknown kind')
    if events is not None:
        events = expand_events(events)
    result = []
    for r in rules:
        if area and not r['id'].startswith(area+'-') or kind and kind != r['kind']:
            continue
        if events is not None and r['events'] != '-' and not events.intersection(r['events'].split(',')):
            continue
        result.append(dict(id=r['id'], kind=r['kind'], events=r['events'], **evaluate(r,profile),
                           requirement=r['requirement'], check=r['check'],
                           scopes=r['scopes'], focus=r['focus']))
    return result


CASE_FIELDS = ('gap', 'alternative', 'missing', 'outside')
CASE_TITLES = ('Пробел или возможность', 'Допустимый вариант', 'Не хватает сведений', 'Вне области')


def parse_guidance(raw, rules):
    """Examples illustrate policy. They are never evaluated as conditions."""
    rows = csv.reader(raw.splitlines(), delimiter='\t', quoting=csv.QUOTE_NONE)
    if next(rows,None) != ['id', *CASE_FIELDS]:
        raise ValueError('Invalid guidance header')
    result = {}
    for row in rows:
        if len(row)!=5 or row[0] in result:
            raise ValueError('Expected one guidance row per rule')
        key, *parts = row
        if len(set(parts)) != 4 or any(
                not t or t!=t.strip() or len(t)>190 or not t.isprintable()
                or re.search(r'[<>\[\]`]',t) for t in parts):
            raise ValueError(f'Invalid guidance for {key}')
        result[key] = dict(zip(CASE_FIELDS,parts))
    if list(result) != [r['id'] for r in rules]:
        raise ValueError('Expected ordered guidance for all rules')
    for rule in rules:
        key = rule['id']
        always = rule['kind']=='product' and any(rule[lv]=='*' for lv in LEVELS)
        if (result[key]['outside']=='*') != always or '*' in list(result[key].values())[:3]:
            raise ValueError(f'Invalid applicability example for {key}')
        if always:
            result[key]['outside'] = None
    return result


def guidance(rules):
    return parse_guidance((CAT/'guidance.tsv').read_text(encoding='utf8'),rules)


def terms(rule,values):
    """Record all clauses, including failed branches. AND within a branch, OR between branches."""
    levels = {}
    for level in LEVELS:
        if rule[level]=='-':
            continue
        groups = []
        for term in rule[level].split(','):
            group = dict(yes=[],no=[],unknown=[])
            for key in [] if term=='*' else term.split('+'):
                value = values.get(key)
                group['unknown' if value is None else 'yes' if value else 'no'].append(key)
            groups.append(group)
        levels[level] = groups
    return levels


def explain(key, request=None):
    from assessment import resolve, run
    facts, sources, rules, _ = load()
    rule = next((r for r in rules if r['id']==key),None)
    if rule is None:
        raise ValueError('Unknown rule ID')
    examples = guidance(rules)
    keys = sorted(set(re.findall('[a-z0-9]+',' '.join(rule[k] for k in LEVELS))))
    result = dict(format='praxislint-explain-1',digest=digest(),rule=rule,
                  guidanceDigest=hashlib.sha256(json.dumps(examples,sort_keys=True).encode()).hexdigest(),
                  examples=examples[key],facts={k:facts[k] for k in keys},
                  sources=[dict(key=k,title=sources[k][0],url=None if k=='local' else sources[k][1],
                                role='local' if k=='local' else 'principle') for k in rule['sources'].split(',')])
    if request is None:
        return result
    # Use the actual plan. Do not substitute a full event window or change the requested kinds.
    plan = run(request)
    if rule['kind'] not in plan['kinds']:
        raise ValueError('Rule outside requested kinds')
    result.update(mode=plan['mode'],revision=plan['revision'],base=plan['base'],window=plan['window'],operations=[])
    for scope in plan['operations']:
        relevant = [item for item in scope['facts'] if item['key'].strip() in keys]
        values,conflicts = resolve(relevant,facts)
        bucket = next(k for k in ('selected','uncertain','excluded') if key in scope[k])
        result['operations'].append(dict(
            component=scope['component'],operation=scope['operation'],paths=scope['paths'],
            eventSource=scope['eventSource'],events=scope['events'],complete=scope['complete'],
            decision=scope[bucket][key],bucket=bucket,conditions=terms(rule,values),
            facts=relevant,conflicts=conflicts))
    return result


def logo(*, dark=False):
    """Embed the packaged artwork so the report works offline under its existing CSP."""
    name = 'logo-dark.svg' if dark else 'logo.svg'
    return Path(__file__).with_name(name).read_text(encoding='utf8').strip()


def render():
    loaded = load()
    payload = json.dumps([*loaded, mapping('events.tsv'), digest(), replacements(),
                          guidance(loaded[2]), dict(zip(CASE_FIELDS,CASE_TITLES))], ensure_ascii=False)
    template = (ROOT / 'docs/template.html').read_text(encoding='utf8')
    marker = '/*CATALOG*/'
    if template.count(marker) != 1:
        raise ValueError('Expected exactly one catalog marker')
    template = template.replace('{{LOGO}}', logo(dark=True))
    return template.replace('{{PRODUCT_VERSION}}', PRODUCT_VERSION).replace(marker, payload.replace('<', r'\u003c'))


def build():
    page = render()
    with NamedTemporaryFile(dir=ROOT, delete=False) as f:
        tmp = Path(f.name)
        f.write(page.encode())
    tmp.chmod(0o644)
    tmp.replace(ROOT / 'catalog.html')


REVIEW_COMMANDS = (
    'quick', 'explain', 'locate', 'revise', 'chains', 'flows', 'requests',
    'brief', 'drift', 'program', 'evidence', 'backlog', 'audit', 'wave', 'coverage', 'map',
)


def review_main():
    if sys.argv[1:] in (['-h'], ['--help']):
        print(f'PraxisLint {PRODUCT_VERSION} review · runner.py COMMAND [OPTIONS]')
        print('Run runner.py COMMAND --help for command options.')
        print(' '.join(REVIEW_COMMANDS))
        return
    if not sys.argv[1:] or sys.argv[1] not in REVIEW_COMMANDS:
        raise SystemExit('Use ' + ', '.join(REVIEW_COMMANDS))
    main(review=True)


def main(*, review=False):
    parser = argparse.ArgumentParser(
        description=f'PraxisLint {PRODUCT_VERSION} · Catalog {VERSION}',
        epilog=None if review else 'Skills: install, doctor, update, rollback, uninstall. Run COMMAND --help or --version.')
    actions = parser.add_subparsers(dest='action', required=True)
    if not review:
        for name in ('check','build','plan','report'):
            actions.add_parser(name)
    from waves import configure
    configure(actions.add_parser('wave'))
    practice = actions.add_parser('audit')
    configure(practice)
    practice.add_argument('--validate',type=Path,metavar='JOB')
    actions.add_parser('coverage').add_argument('--html',action='store_true')
    from discovery import discover, parser_args
    parser_args(actions.add_parser('map'))
    import quick
    quick.configure(actions)
    explain_cmd = actions.add_parser('explain',help='Show a rule and contrasting examples')
    explain_cmd.add_argument('id')
    explain_cmd.add_argument('--plan',action='store_true',help='Explain decisions for a plan request on stdin')
    if not review:
        flat = actions.add_parser('select')
        flat.add_argument('--area')
        flat.add_argument('--kind', choices=KINDS)
        flat.add_argument('--event', action='append')
    from program import configure as configure_program
    configure_program(actions)
    import brief
    import drift
    brief.configure(actions)
    drift.configure(actions)
    args = parser.parse_args()
    try:
        if args.action in ('brief','drift'):
            result = (brief if args.action=='brief' else drift).command(args)
            print(result if isinstance(result,str) else json.dumps(
                result,ensure_ascii=False,indent=2,allow_nan=False))
        elif args.action in ('program','evidence','backlog','flows','requests','chains','revise','locate'):
            from program import command
            result=command(args)
            print(result if isinstance(result,str) else json.dumps(
                result,ensure_ascii=False,indent=2,allow_nan=False))
        elif args.action == 'quick':
            scope = quick.prepare(args.repo, args.revision, args.base)
            if args.report:
                scope = quick.report(scope, strict_json(sys.stdin.read()))
            print(json.dumps(scope, ensure_ascii=False, indent=2, allow_nan=False))
        elif args.action == 'map':
            print(json.dumps(discover(args.repo, args.revision, registrations=args.registrations), ensure_ascii=False, indent=2))
        elif args.action == 'explain':
            payload = strict_json(sys.stdin.read()) if args.plan else None
            if args.plan and not isinstance(payload,dict):
                raise ValueError('Expected a plan request')
            print(json.dumps(explain(args.id,payload),ensure_ascii=False,indent=2,allow_nan=False))
        elif args.action == 'build':
            build()
        elif args.action == 'check':
            if (ROOT / 'catalog.html').read_text(encoding='utf8') != render():
                parser.error('Rebuild catalog.html')
            print('OK:', len(load()[2]), 'rules', digest())
        else:
            payload = strict_json(sys.stdin.read())
            if args.action == 'audit':
                from audit import command
                result = command(payload,args)
                if args.html:
                    print(result)
                    return
            elif args.action == 'wave':
                from waves import wave, render_session
                if args.html:
                    if args.limit is not None or args.width is not None or args.reply:
                        raise ValueError('Use --html on a saved session')
                    print(render_session(payload))
                    return
                answers = [strict_json(path.read_text(encoding='utf8')) for path in args.reply]
                result = wave(payload, answers, args.limit, args.width, args.export)
            elif args.action == 'coverage':
                from deep_audit import coverage, render as render_coverage
                if args.html:
                    print(render_coverage(payload))
                    return
                result = coverage(payload)
            elif args.action == 'select':
                result = select(payload, args.area, args.kind, args.event)
            else:
                from assessment import run
                result = run(payload, assess=args.action=='report')
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError) as err:
        parser.error(str(err))


if __name__ == '__main__':
    if sys.argv[1:] == ['--version']:
        print(f'PraxisLint {PRODUCT_VERSION} · Catalog {VERSION}')
    elif sys.argv[1:2] and sys.argv[1] in ('install', 'update', 'doctor', 'uninstall', 'rollback'):
        from manage import main as manage_skills
        raise SystemExit(manage_skills())
    else:
        main()
