"""Bounded review hints from a local commit. Never run the target or infer coverage."""
from collections import Counter, defaultdict
from html import escape
from pathlib import PurePosixPath
import re

import discovery
import evidence


MAX_PER_KIND = 64
MAX_REFERENCES = 4096
MAX_LINE = 2048
TITLES = {
    'cli': 'Команды и точки запуска', 'worker': 'Фоновые обработчики',
    'schedule': 'Плановые запуски', 'maintenance': 'Обслуживание данных',
    'shutdown': 'Остановка', 'restart': 'Перезапуск',
    'artifact-write': 'Публикация артефакта', 'artifact-read': 'Чтение артефакта',
}


def rules(**patterns):
    return [(kind, re.compile(pattern)) for kind, pattern in patterns.items()]


# Match registration and execution sites, not every mention of a job or signal.
CODE = rules(
    cli=r"""^(?:Use:\s*["'`]|(?:[\w.]+\.)?add_parser\(|@(?:[\w.]+\.)?(?:command|group)\b|"""
        r"""if __name__\s*==\s*["']__main__["']|func main\(|fn main\(|(?:program|yargs)\.command\()""",
    worker=r'^(?:@(?:[\w.]+\.)?(?:shared_task|task|actor|job|KafkaListener|RabbitListener|Processor)\b|'
           r'(?:async )?def \w+_(?:task|job)\(|go (?:[\w.]*[Ww]orker\w*|[\w.]*[Cc]onsume\w*|'
           r'[\w.]*[Ll]oop|[\w.]+\.Run)\()|'
           r'\b(?:asyncio\.create_task|threading\.Thread|tokio::spawn|new Worker|'
           r'\w+\.(?:basic_consume|start_consuming|add_task|enqueue|ConsumeClaim))\(',
    schedule=r'\b(?:time\.(?:NewTicker|Tick)|\w+\.(?:AddFunc|AddJob|add_job|add_periodic_task)|'
             r'crontab|cron\.schedule|setInterval|schedule\.every|scheduleAtFixedRate)\(|'
             r'^@(?:Scheduled|Cron|periodic_task)\b',
    restart=r'''^(?:case |Use:\s*|[\w.]+\.add_parser\()["']restart\b|\b(?:os\.execv[pe]*|syscall\.Exec)\(''',
    shutdown=r'\b(?:signal\.(?:NotifyContext|Notify|signal)|\w+\.(?:Shutdown|add_signal_handler|'
             r'addShutdownHook|shutdown|shutdown_gracefully))\(|'
             r"""\bprocess\.(?:once|on)\(\s*['"]SIG(?:TERM|INT)['"]|^@PreDestroy\b""",
)

# Restrict names to declaration/command positions. Ordinary string values are common.
MAINTENANCE = re.compile(
    r"""^(?:func (?:\([^)]*\) )?|(?:async )?(?:def|function|fn) |(?:case |Use:\s*|[\w.]+\.add_parser\()["'`])"""
    r'(?i:(?:run_?)?(?:backfill|reindex|rebuild|migrate|repair|prune|cleanup|compact|reconcile|'
    r'backup|restore|vacuum|purge))(?:[A-Z_\-]|\b)')

DEPLOY = rules(
    worker=r'^(?:kind:\s*Job\b|worker:\s+\S+\s+\S|(?:- |run: )?(?:celery\b.*\bworker|rq worker|sidekiq)\b)',
    schedule=r"""^(?:kind:\s*CronJob\b|(?:- )?cron:\s*\S|On(?:Calendar|UnitActiveSec|BootSec)=|"""
             r"""(?:if:|only:|-).*\b(?:schedules|CI_PIPELINE_SOURCE\b.*\bschedule)\b|cron\s*\()""",
    shutdown=r'^(?:preStop:|terminationGracePeriodSeconds:|ExecStop=|KillSignal=|STOPSIGNAL\s+|trap .+\bTERM\b)',
    restart=r'^(?:Restart=|restart(?:Policy)?:|(?:- |run: )?(?:kubectl rollout restart|systemctl restart)\b)',
    maintenance=r'^(?:- |run: )?(?:pg_dump|pg_restore|vacuumdb|alembic upgrade|python\d? manage\.py migrate)\b',
)
UPLOAD = re.compile(r'^(?:(?:- )?uses:\s*actions/upload-artifact@|artifacts:|archiveArtifacts\b)')
DOWNLOAD = re.compile(r'^(?:(?:- )?uses:\s*actions/download-artifact@|copyArtifacts\b)')
CRON = re.compile(r'^(?:@(?:hourly|daily|weekly|monthly|yearly|reboot)\s+|(?:[\d*/?,\-]+\s+){5})\S')

# Literal arguments stay in memory only. A match must end at an argument boundary.
LITERAL = r"""\(\s*(?P<quote>['"`])(?P<name>[\w./ -]{1,240})(?P=quote)\s*"""
FILE_CALL = re.compile(
    r'\b(?P<api>(?:os|ioutil)\.(?:Create|Open|WriteFile|ReadFile)|'
    r'(?:fs\.)?(?:writeFile|readFile)(?:Sync)?|(?:std::)?fs::(?:write|read|read_to_string)|'
    r'Path|open)' + LITERAL + r'(?=[,)])')
MODE = re.compile(r""",\s*(?:mode\s*=\s*)?['"]([arwx])[bt+]*['"]""")
PATH_METHOD = re.compile(r'\)\.(read|write)_(?:text|bytes)\(')


def references(line):
    for match in FILE_CALL.finditer(line):
        api = match['api']
        tail = line[match.end():]
        if api == 'Path':
            method = PATH_METHOD.match(tail)
            if not method:
                continue
            write = method[1] == 'write'
        elif api == 'open':
            mode = MODE.match(tail)
            if not mode and not tail.startswith(')'):
                continue
            write = bool(mode and mode[1] != 'r')
        else:
            write = 'write' in api.lower() or api == 'os.Create'
        yield match['name'], 'artifact-write' if write else 'artifact-read'


def eligible(path):
    if not evidence.safe_path(path):
        return False
    p = PurePosixPath(path.lower())
    if discovery.SKIP.intersection(p.parts) or re.search(r'(^test_|_test\.|\.(test|spec|min)\.)', p.name):
        return False
    return (p.suffix in discovery.SOURCES | {'.sh', '.bash', '.service', '.timer', '.cron', '.yaml', '.yml'}
            or p.name in {'crontab', 'dockerfile', 'procfile', 'jenkinsfile'} or 'cron.d' in p.parts)


def collect(repo, revision, paths, *, per_kind=None):
    if per_kind is None:
        per_kind=MAX_PER_KIND
    stats = Counter()
    by_source = defaultdict(list)
    for key, entry in paths.items():
        by_source[entry.get('source')].append(key)
    grouped = defaultdict(list)
    refs = defaultdict(lambda: defaultdict(set))

    def record(kind, path, n):
        source = f'{path}:{n}'
        if len(grouped[kind]) >= per_kind:
            stats['truncated'] += 1
            return
        grouped[kind].append(dict(kind=kind, source=source, paths=by_source.get(source, [])))

    for path, body in discovery.blobs(repo, revision, stats, select=eligible):
        p = PurePosixPath(path.lower())
        code = p.suffix in discovery.SOURCES
        cron = p.name == 'crontab' or p.suffix == '.cron' or 'cron.d' in p.parts
        ci = 'ci' in evidence.path_kinds(path)
        for n, raw in enumerate(body.split('\n'), 1):
            if len(raw) > MAX_LINE:
                stats['longLines'] += 1
                continue
            line = raw.strip()
            if not line or line.startswith(('#', '//', '/*')) or (not cron and line.startswith('* ')):
                continue
            for kind, pattern in CODE if code else DEPLOY:
                if pattern.search(line):
                    record(kind, path, n)
            if code:
                if MAINTENANCE.match(line):
                    record('maintenance', path, n)
                for name, kind in references(line):
                    if stats['references'] >= MAX_REFERENCES:
                        stats['overReferenceLimit'] += 1
                        continue
                    refs[name][kind].add((path, n))
                    stats['references'] += 1
            elif cron and CRON.match(line):
                record('schedule', path, n)
            elif ci:
                if UPLOAD.match(line):
                    record('artifact-write', path, n)
                if DOWNLOAD.match(line):
                    record('artifact-read', path, n)

    # Avoid a writer x reader product even for a frequently used file.
    linked = set()
    for sides in refs.values():
        if len(sides) == 2:
            for kind, sites in sides.items():
                other = sides['artifact-read' if kind == 'artifact-write' else 'artifact-write']
                files = {file for file, _ in other}
                linked.update((kind, file, n) for file, n in sites if files != {file})
    for kind, path, n in sorted(linked):
        record(kind, path, n)
    candidates = [item for kind in TITLES for item in grouped[kind]]
    return dict(revision=revision, stats=dict(stats), candidates=candidates)


def section(index):
    stats = index['stats']
    groups = defaultdict(list)
    for row in index['candidates']:
        groups[row['kind']].append(row)
    parts = ['<h2>Фоновые процессы и обмен артефактами</h2>',
             '<p>Подсказки для проверки по коду. Совпадение строки с входом не доказывает связь. '
             'Отсутствие подсказок не исключает другие процессы.</p>',
             f'<p>Прочитано файлов · {escape(str(stats.get("read", 0)))}. '
             f'Найдено кандидатов · {len(index["candidates"])}</p>']
    if any(stats.get(k) for k in ('overLimit', 'longLines', 'overReferenceLimit', 'truncated')):
        parts.append('<p class="notice">Достигнут лимит. Часть материалов или подсказок пропущена.</p>')
    for kind, rows in groups.items():
        parts.append('<details class="block"><summary>' + escape(TITLES.get(kind, kind)) +
                     f' · {len(rows)}</summary>')
        for row in rows:
            keys = ', '.join(row['paths']) or 'Нет точного совпадения'
            parts.append('<p><code>' + escape(row['source']) + '</code> · ' + escape(keys) + '</p>')
        parts.append('</details>')
    return ''.join(parts)
