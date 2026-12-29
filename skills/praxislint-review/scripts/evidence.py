"""Index candidate sources at a local Git commit. No findings or inferred facts."""
from collections import Counter
from pathlib import PurePosixPath
import re

import discovery


MAX_PER_KIND = 24
MAX_COMMITS = 32
MAX_CHANGES = 128
EXCLUDE = discovery.EVIDENCE_EXCLUDE
DOCUMENTS = {'.md', '.mdx', '.rst', '.txt', '.adoc', '.puml', '.plantuml', '.mmd', '.dsl'}

# Each match names a place to look, including when the text denies a property.
MARKERS = {
    'c4': r'c4(?:context|container|component|dynamic|deployment)?|structurizr',
    'adr': r'adrs?|architectur(?:e|al) decision records?|архитектурн\w* решени\w*',
    'sla': r'sla|service level agreement',
    'slo': r'slo|sli|service level objective|бюджет ошибок',
    'sre': r'sre|runbooks?|on[- ]?call|дежурств\w*|site reliability engineering',
    'load-test': r'load[ -]?test(?:s|ing)?|k6|locust|jmeter|нагрузочн\w* тест\w*',
    'process': r'post[- ]?mortems?|retrospectives?|incident reviews?|разбор инцидент\w*',
}
PATTERNS = {kind: re.compile(r'\b(?:' + pattern + r')\b', re.I)
            for kind, pattern in MARKERS.items()}
HINTS = {
    'c4': 'boundary', 'adr': 'decision', 'ci': 'ci', 'sla': 'slo', 'slo': 'slo',
    'load-test': 'load', 'tests': 'testsuite', 'owners': 'team', 'contract': 'api',
    'deployment': 'deploy', 'infrastructure': 'iac', 'dependencies': 'deps',
    'migration': 'schema',
}


def _candidate_path(path):
    """Filter the tree before discovery counts and redacts sensitive paths."""
    return discovery.candidate_path(path)


def safe_path(path):
    """History and imported references must apply the same filter as blob reads."""
    return _candidate_path(path) and not discovery.sensitive(path)


def path_kinds(path):
    p = PurePosixPath(path.lower())
    name, ext, dirs = p.name, p.suffix, set(p.parts[:-1])
    if name in ('agents.md', 'agents.override.md'):
        return {'instructions'}
    kinds = set()
    if ext in DOCUMENTS or name in {'readme', 'contributing', 'changelog'}:
        kinds.add('documentation')
        label = str(p).replace('_', ' ')
        kinds.update(kind for kind, pattern in PATTERNS.items() if pattern.search(label))
        if 'decisions' in dirs:
            kinds.add('adr')
        if (p.stem in {'contributing', 'changelog', 'pull_request_template', 'security',
                       'release', 'releases', 'process', 'incident', 'review'}
                or dirs & {'incidents', 'reviews', 'process', 'merge_request_templates',
                           'pull_request_template', 'releases', 'postmortems'}):
            kinds.add('process')
    if name == 'codeowners':
        kinds.add('owners')
    if name in {'jenkinsfile', '.gitlab-ci.yml', '.gitlab-ci.yaml', '.travis.yml',
                'azure-pipelines.yml', 'bitbucket-pipelines.yml'} or (
            ext in {'.yml', '.yaml'} and (str(p).startswith(('.github/workflows/', '.gitlab/ci/'))
                                         or '.circleci' in dirs)):
        kinds.add('ci')
    if name in {'dockerfile', 'werf.yaml', 'chart.yaml', 'compose.yaml', 'docker-compose.yml',
                'kustomization.yaml'} or (ext in {'.yaml', '.yml'} and dirs & {'deploy', 'k8s', 'helm'}):
        kinds.add('deployment')
    if ext == '.tf' or name == 'terragrunt.hcl':
        kinds.add('infrastructure')
    if name in {'requirements.txt', 'pyproject.toml', 'package.json', 'go.mod', 'cargo.toml', 'pom.xml'}:
        kinds.add('dependencies')
    if ext in {'.proto', '.graphql'} or (p.stem in {'openapi', 'swagger'} and ext in {'.yaml','.yml','.json'}):
        kinds.add('contract')
    if 'migrations' in dirs and ext in discovery.SOURCES | {'.sql'}:
        kinds.add('migration')
    if ext in discovery.SOURCES and (dirs & {'tests', 'test', '__tests__'}
                                     or re.search(r'(^test_|_test\.|\.(test|spec)\.)', name)):
        kinds.add('tests')
    load_scenario = (dirs & {'k6', 'loadtests', 'load-tests', 'load_tests', 'locust', 'jmeter'}
                     or p.parts[-3:-1] == ('tests', 'load')
                     or p.stem.endswith(('.k6', 'loadtest', 'load_test', 'load-test')))
    if (ext == '.jmx' or name == 'locustfile.py'
            or (load_scenario and ext in discovery.SOURCES | {'.yaml', '.yml'})):
        kinds.add('load-test')
    if ext in {'.json', '.yml', '.yaml'}:
        if dirs & {'alerts', 'dashboards', 'monitoring', 'sre'}:
            kinds.add('sre')
        if p.stem == 'slo' or dirs & {'slo', 'slos'}:
            kinds.add('slo')
    return kinds


def locations(path, body):
    kinds = path_kinds(path)
    lines = {}
    if 'documentation' in kinds:
        for kind, pattern in PATTERNS.items():
            match = pattern.search(body)
            if match:
                lines[kind] = body.count('\n', 0, match.start()) + 1
    for kind in sorted(kinds | lines.keys()):
        row = dict(kind=kind, source=path, match='path')
        if kind in lines:
            row.update(match='marker', line=lines[kind])
        yield row


def history(repo, base, revision):
    if discovery.git(repo, 'cat-file', '-t', base).strip() != b'commit':
        raise ValueError('Expected a base commit')
    commits = discovery.git(repo, 'rev-list', f'--max-count={MAX_COMMITS+1}',
                            f'{base}..{revision}', '--').decode('ascii').splitlines()
    shallow = discovery.git(repo, 'rev-parse', '--is-shallow-repository').strip() == b'true'
    records = discovery.git(repo, 'diff-tree', '-r', '--no-commit-id', '--raw', '-z',
                            '--no-ext-diff', '--no-textconv', '--no-renames', base, revision, '--')
    changes, filtered, omitted = [], 0, 0
    fields = iter(records.split(b'\0'))
    for header in fields:
        if not header:
            continue
        old, new, _, _, status = header[1:].split()
        path = next(fields).decode('utf8', 'replace')
        if not {old, new} <= {b'000000', b'100644', b'100755'} or not safe_path(path):
            filtered += 1
        elif len(changes) == MAX_CHANGES:
            omitted += 1
        else:
            changes.append(dict(source=path, status=status.decode('ascii')))
    return dict(commits=commits[:MAX_COMMITS], truncated=len(commits) > MAX_COMMITS,
                shallow=shallow, changes=changes, filtered=filtered, omitted=omitted)


def hints(sources):
    return [dict(fact=HINTS[row['kind']], value=None, source=row['source'], kind=row['kind'])
            for row in sources if row['kind'] in HINTS]


def commit_id(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', value)


def collect(repo, revision, base=None):
    if not repo or not commit_id(revision) or (base is not None and not commit_id(base)):
        raise ValueError('Expected repository root and full commit IDs')
    algorithm = discovery.git(repo, 'rev-parse', '--show-object-format').strip()
    if len(revision) != {b'sha1':40, b'sha256':64}.get(algorithm) or (base and len(base) != len(revision)):
        raise ValueError('Commit ID does not match repository format')

    def select(path):
        return _candidate_path(path) and bool(path_kinds(path))

    stats, counts, sources = Counter(), Counter(), []
    for path, body in discovery.blobs(repo, revision, stats, select):
        for row in locations(path, body):
            counts[row['kind']] += 1
            if counts[row['kind']] <= MAX_PER_KIND:
                sources.append(row)
            else:
                stats['truncated'] += 1
    return dict(revision=revision, base=base, sources=sources, profileHints=hints(sources),
                stats=dict(stats), history=history(repo, base, revision) if base else None)


def validate(data, revision):
    """Check the shape and revision of untrusted metadata. This cannot attest to its origin."""
    def check(ok):
        if not ok:
            raise ValueError('Invalid evidence or mismatched revision')

    def fields(obj, keys):
        check(isinstance(obj, dict) and set(obj) == set(keys.split()))

    def count(value):
        check(type(value) is int and value >= 0)

    fields(data, 'revision base sources profileHints stats history')
    check(commit_id(revision) and data['revision'] == revision)
    stats = data['stats']
    check(isinstance(stats, dict) and set(stats) <= {
        'read', 'filtered', 'overLimit', 'nonRegular', 'binary', 'truncated', 'redacted'})
    for value in stats.values():
        count(value)
    seen, counts = set(), Counter()
    check(isinstance(data['sources'], list))
    for row in data['sources']:
        check(isinstance(row, dict))
        marker = row.get('match') == 'marker'
        fields(row, 'kind source match line' if marker else 'kind source match')
        path, kind = row['source'], row['kind']
        check(isinstance(path, str) and safe_path(path) and isinstance(kind, str))
        kinds = path_kinds(path)
        if marker:
            check('documentation' in kinds and kind in MARKERS)
            check(type(row['line']) is int and 1 <= row['line'] <= discovery.MAX_BYTES)
        else:
            check(row['match'] == 'path' and kind in kinds)
        counts[kind] += 1
        check(counts[kind] <= MAX_PER_KIND and (kind, path) not in seen)
        seen.add((kind, path))
    check(data['profileHints'] == hints(data['sources']))
    base, log = data['base'], data['history']
    if base is None:
        check(log is None)
        return data
    check(commit_id(base) and len(base) == len(revision))
    fields(log, 'commits truncated shallow changes filtered omitted')
    check(type(log['truncated']) is bool and type(log['shallow']) is bool)
    count(log['filtered'])
    count(log['omitted'])
    check(isinstance(log['commits'], list) and len(log['commits']) <= MAX_COMMITS)
    check(all(commit_id(sha) and len(sha) == len(revision) for sha in log['commits']))
    check(isinstance(log['changes'], list) and len(log['changes']) <= MAX_CHANGES)
    for row in log['changes']:
        fields(row, 'source status')
        check(isinstance(row['source'], str) and safe_path(row['source']))
        check(row['status'] in ('A', 'M', 'D'))
    return data
