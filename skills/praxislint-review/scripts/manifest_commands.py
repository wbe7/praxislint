"""Static names from explicit package declarations. Never resolve or run targets."""
import json
from pathlib import PurePosixPath
import re

import discovery

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

FILES = ('package.json', 'composer.json', 'pyproject.toml')
LIMIT = 65536
NAME = re.compile(r'[\w][\w.+-]{0,79}')


def unique(pairs):
    obj = {}
    for name, value in pairs:
        if name in obj:
            raise ValueError('Ambiguous metadata')
        obj[name] = value
    return obj


def invalid(_):
    raise ValueError('Invalid number')


def local_path(value):
    if not isinstance(value, str):
        return False
    path = value.removeprefix('./')
    # Targets are metadata, never read. A package can legitimately publish
    # a build artifact outside the discovery reader's allowed directories.
    return bool(0 < len(path) <= 320 and path == path.strip() and path.isprintable()
                and re.fullmatch(r'[\w. /+()-]+', path) and not discovery.sensitive(path)
                and not set(path.split('/')) & {'', '.', '..'})


def objects(table, stats):
    if isinstance(table, dict):
        return table.items()
    stats['registrationSyntax'] += 1
    return ()


def sequence(table, stats):
    if isinstance(table, list):
        return table
    stats['registrationSyntax'] += 1
    return ()


def declared(filename, doc, stats):
    if filename == 'pyproject.toml':
        project = doc.get('project', {})
        if not isinstance(project, dict):
            stats['registrationSyntax'] += 1
            return
        dynamic = sequence(project.get('dynamic', []), stats)
        if any(not isinstance(key, str) or not key.strip() for key in dynamic):
            stats['registrationSyntax'] += 1
        groups = project.get('entry-points', {})
        if not isinstance(groups, dict):
            stats['registrationSyntax'] += 1
            groups = {}
        for field, surface, group in [('scripts','command','console_scripts'),
                                      ('gui-scripts','action','gui_scripts')]:
            if field in dynamic:
                if field in project:
                    stats['registrationSyntax'] += 1
                stats['registrationLimit'] += 1
                continue
            if group in groups:
                stats['registrationSyntax'] += 1
                continue
            for name, ref in objects(project.get(field, {}), stats):
                module, _, member = ref.partition(':') if isinstance(ref, str) else ('','','')
                if all(part.isidentifier() for side in (module, member) for part in side.strip().split('.')):
                    yield surface, name
                else:
                    stats['registrationSyntax'] += 1
        return
    if filename == 'composer.json':
        for path in sequence(doc.get('bin', []), stats):
            if local_path(path):
                yield 'command', PurePosixPath(path).name
            else:
                stats['registrationSyntax'] += 1
        return

    directories = doc.get('directories')
    bins = doc.get('bin', {})
    if 'directories' in doc and not isinstance(directories, dict):
        stats['registrationSyntax'] += 1
    if isinstance(directories, dict) and 'bin' in directories:
        if 'bin' in doc:
            stats['registrationSyntax'] += 1
        stats['registrationLimit'] += 1  # Directory expansion is outside literal discovery.
        bins = {}
    if isinstance(bins, str):
        package = doc.get('name')
        if isinstance(package, str) and re.fullmatch(r'(?:@[\w.-]+/)?[\w.-]+', package):
            bins = {package.split('/')[-1]: bins}
    for name, path in objects(bins, stats):
        if local_path(path):
            yield 'command', name
        else:
            stats['registrationSyntax'] += 1

    contributions = doc.get('contributes')
    if 'contributes' in doc and not isinstance(contributions, dict):
        stats['registrationSyntax'] += 1
    if isinstance(contributions, dict) and 'commands' in contributions:
        engines = doc.get('engines')
        version = engines.get('vscode') if isinstance(engines, dict) else None
        if not isinstance(version, str) or not version.strip() or version.strip() == '*':
            stats['registrationSyntax'] += 1
            return
        for item in sequence(contributions['commands'], stats):
            title = item.get('title') if isinstance(item, dict) else None
            if not isinstance(title, str) or not title.strip():
                stats['registrationSyntax'] += 1
                continue
            yield 'action', item.get('command')


def commands(path, body, stats):
    filename = PurePosixPath(path).name
    if filename not in FILES:
        return
    toml = filename == 'pyproject.toml'
    if len(body.encode('utf8')) > LIMIT or (toml and tomllib is None):
        stats['registrationLimit'] += 1
        if toml and tomllib is None:
            stats['tomlUnavailable'] += 1
        return
    try:
        if '\ufffd' in body:
            raise ValueError('Invalid text')
        doc = (tomllib.loads(body) if toml else
               json.loads(body, object_pairs_hook=unique, parse_constant=invalid))
        if not isinstance(doc, dict):
            raise ValueError('Expected metadata object')
    except (ValueError, RecursionError, OverflowError):
        stats['registrationSyntax'] += 1
        return
    for surface, name in declared(filename, doc, stats):
        if not isinstance(name, str) or not NAME.fullmatch(name) or discovery.sensitive(name):
            stats['registrationSyntax'] += 1
            continue
        yield surface, name
