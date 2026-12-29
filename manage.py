"""Offline installation of two complete skills from the current trusted kit."""
import argparse
import hashlib
from io import BytesIO
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import mkdtemp
from zipfile import BadZipFile, ZipFile

import bundle
from praxislint import PRODUCT_VERSION, ROOT, VERSION, render

NAMES = (bundle.INIT, bundle.REVIEW)
AGENTS = {'codex': '.agents', 'claude': '.claude', 'openclaw': '.openclaw',
          'cursor': '.cursor', 'gemini': '.gemini'}
RECEIPT = '.praxislint-installed'
MARK = f'PraxisLint {PRODUCT_VERSION}\n'.encode()
# Digests of the two unmodified folders from the published v0.9.0 skills ZIP.
LEGACY = ('7afb8619e17f5395fdf18e220b334b62879d7214f8c0faddb67830a383495fc2',
          '3b71d9ceace27ef1c72ce39727050d9c665b9bec09df9eb1f090bc162d791b9e')


# Both trees are identical for a manual copy and the user installer in v0.9.1.
PREVIOUS = ('25cbc53d98cacad3df7c8d4212363dcbb68bf4c0676822d8e254137b4b9a83bf',
            '00f96dc21e4eb4ddb573c3b9b2c45895f446262184c6500fcd626750787b4e13')
PREVIOUS_MARK = b'PraxisLint 0.9.1\n'


# Published v0.9.2. Verify the archive bytes before opening a rollback ZIP.
V092 = ('22d448e87333e9b6061680426a2ccfbef03c2a3189739fe02021165f7d254677',
        'd5fe25cd1c7a2163b5c7ab60fd89da91ff68cea220434fd18401a1af5455b7bc')
V092_MARK = b'PraxisLint 0.9.2\n'
V092_ZIP = 'eeec6e3038d81523f092044407451744664aba59b95097601f81f38cac53fa48'


def rollback_items(path):
    check_type(path, False)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != V092_ZIP:
        raise ValueError('Expected the exact v0.9.2 praxislint-skills.zip. Check its SHA-256.')
    with ZipFile(BytesIO(data)) as archive:
        return {k: archive.read(k) for k in archive.namelist()}


def check_type(path, directory):
    info = path.lstat()
    if (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)):
        raise ValueError(f'Unexpected file or link: {path}. Choose another --dir.')


def digest(files):
    result = hashlib.sha256()
    for name, data in sorted(files.items()):
        result.update(name.encode() + b'\0' + hashlib.sha256(data).digest())
    return result.hexdigest()


def fingerprint(folder, *, omit_cache=False):
    """Hash names and content. Refuse links, special files and extra empty folders."""
    files = {}

    def visit(path):
        check_type(path, True)
        entries = list(path.iterdir())
        if not entries and not (omit_cache and path == folder / 'scripts/__pycache__'):
            raise ValueError(f'Empty folder: {path}. Keep your copy and use another --dir.')
        for child in entries:
            if stat.S_ISDIR(child.lstat().st_mode):
                visit(child)
            else:
                check_type(child, False)
                if omit_cache and path == folder / 'scripts/__pycache__' and child.suffix == '.pyc':
                    continue
                files[child.relative_to(folder).as_posix()] = child.read_bytes()

    visit(folder)
    return digest(files)


def inventory(folder):
    return tuple(fingerprint(folder / name) if os.path.lexists(folder / name) else None
                 for name in NAMES)


def receipt(folder):
    path = folder / RECEIPT
    if not os.path.lexists(path):
        return None
    check_type(path, False)
    return path.read_bytes()


def kit():
    manifest = ROOT / 'CONTENTS.sha256'
    if manifest.exists():
        names = set()
        for line in manifest.read_text(encoding='utf8').splitlines():
            expected, name = line.split('  ', 1)
            names.add(name)
            path = ROOT / name
            if (not path.resolve().is_relative_to(ROOT) or
                    hashlib.sha256(path.read_bytes()).hexdigest() != expected):
                raise ValueError(f'Damaged kit: {name}. Extract the release to a fresh directory.')
    elif (ROOT / 'REVISION').exists() or (ROOT / 'skills').exists():
        raise ValueError('Missing CONTENTS.sha256. Extract the complete release again.')
    if (ROOT / 'catalog.html').read_text(encoding='utf8') != render():
        raise ValueError('Catalog mismatch. Restore the complete kit.')
    items = dict(bundle.files())
    archive = ROOT / 'praxislint-skills.zip'
    if manifest.exists():
        required = {'REVISION', 'praxislint.py', 'manage.py', 'catalog.html', archive.name}
        required.update('skills/' + key for key in items)
        if not required <= names or any((ROOT / 'skills' / key).read_bytes() != data
                                        for key, data in items.items()):
            raise ValueError('Incomplete release or mismatched skills. Extract a fresh kit.')
    if manifest.exists() or archive.exists():
        bundle.verify(archive, items)
    else:
        bundle.validate(items)
    for key, data in items.items():
        if key.endswith('.py'):
            compile(data, key, 'exec')
    return items


def stage(folder, items, mark):
    for key, data in items.items():
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (folder / RECEIPT).write_bytes(mark)


def swap(root, work, before, marker, after, remove, mark):
    """Move only known names. Keep original bytes if a rename or check fails."""
    old = work / 'old'
    old.mkdir()
    moved, added = [], []
    try:
        for name in (*NAMES, RECEIPT):
            if os.path.lexists(root / name):
                (root / name).rename(old / name)
                moved.append(name)
        if inventory(old) != before or receipt(old) != marker:
            raise ValueError('Installation changed during operation. Close other writers.')
        if not remove:
            for name in (*NAMES, RECEIPT):
                if os.path.lexists(root / name):
                    raise ValueError(f'New file at destination: {root / name}')
                (work / 'new' / name).rename(root / name)
                added.append(name)
            if inventory(root) != after or receipt(root) != mark:
                raise ValueError('Installed files differ from staged files.')
    except BaseException:
        for name in reversed(added):
            (root / name).rename(work / 'new' / name)
        for name in reversed(moved):
            if os.path.lexists(root / name):
                raise OSError(f'Conflict at {root / name}')
            (old / name).rename(root / name)
        raise


def manage(root, action, items, preview, rollback_zip=None):
    if os.path.lexists(root):
        check_type(root, True)
        if (root / '.praxislint-lock').exists():
            raise ValueError('Installation locked. Check running operations and recovery folders.')
    if root.resolve().is_relative_to(ROOT) or any(
            ROOT.is_relative_to((root / name).resolve()) for name in NAMES):
        raise ValueError('Keep the installation outside this kit. Choose another --dir.')
    current = inventory(root)
    marker = receipt(root)
    empty = current == (None, None) and marker is None
    # Compare with our own payload, never trust paths or hashes from an installation.
    wanted = tuple(digest({key.split('/', 1)[1]: data for key, data in items.items()
                           if key.startswith(name + '/')}) for name in NAMES)
    mark = MARK
    if action == 'rollback':
        if current != wanted or marker != MARK or rollback_zip is None:
            raise ValueError('Rollback requires an unchanged managed 0.9.3 pair and the 0.9.2 skills ZIP.')
        items = rollback_items(rollback_zip)
        wanted, mark = V092, V092_MARK
        print('Verified v0.9.2 skills ZIP. After rollback use the original 0.9.2 CLI.')
    elif current == wanted and marker in (None, MARK):
        print(f'Both skills match {PRODUCT_VERSION} (' + ('managed)' if marker else 'manual)'))
        if action != 'uninstall':
            return
        if marker is None:
            raise ValueError('Manual installation. Remove only your own verified folders.')
    elif empty:
        if action == 'uninstall':
            print('Already absent.')
            return
        if action != 'install':
            raise ValueError('No skills here. Run install with the same --agent or --dir.')
    elif ((current == V092 and marker in (None, V092_MARK))
          or (current == PREVIOUS and marker in (None, PREVIOUS_MARK))
          or (current == LEGACY and marker is None)):
        kind = 'managed' if marker else 'manual'
        version = {V092: '0.9.2', PREVIOUS: '0.9.1', LEGACY: '0.9.0'}[current]
        print(f'Verified {kind} installation {version}. Keep the old kit for pending sessions.')
        if action != 'update':
            raise ValueError('Use update from this kit to migrate both skills together.')
    elif (marker is None and current[0] == LEGACY[0] and current[1]
          and fingerprint(root / bundle.REVIEW, omit_cache=True) == LEGACY[1]):
        # Diagnostics only. Never authorize a replacement based on a partial hash.
        raise ValueError('0.9.0 differs only by scripts/__pycache__ (.pyc cache paths). '
                         'Nothing removed. Move the entire cache folder outside skills, '
                         'keep it as a backup, then retry update --dry-run.')
    else:
        raise ValueError('Modified, incomplete or foreign installation. Compare both folders '
                         'with the original kit. Keep your files and use a fresh --dir.')
    print(action, *NAMES, RECEIPT, 'in', root)
    if preview:
        print('Preview only. No changes.')
        return
    root.mkdir(parents=True, exist_ok=True)
    lock = root / '.praxislint-lock'
    lock.mkdir()
    try:
        work = Path(mkdtemp(prefix='.praxislint-', dir=root))
        try:
            if action != 'uninstall':
                stage(work / 'new', items, mark)
                if inventory(work / 'new') != wanted:
                    raise ValueError('Staging failed. Check the destination filesystem.')
            swap(root, work, current, marker, wanted, action == 'uninstall', mark)
        except BaseException:
            if ((work / 'old').exists() and any((work / 'old').iterdir())
                    or (work / 'new').exists() and
                    (inventory(work / 'new') != wanted or receipt(work / 'new') != mark)):
                print(f'Recovery files retained in {work}. Save both old/ and new/. '
                      'Restore original folders and receipt from old/ only to vacant paths '
                      'before retrying.', file=sys.stderr)
            else:
                shutil.rmtree(work)
            raise
        shutil.rmtree(work)
    finally:
        lock.rmdir()
    print('Done. Refresh your agent session.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'doctor', 'update', 'uninstall', 'rollback'])
    parser.add_argument('--skills-zip', type=Path, help='Rollback only: official v0.9.2 skills ZIP')
    target = parser.add_mutually_exclusive_group()
    target.add_argument('--agent', choices=AGENTS, default='codex', help='Default: codex')
    target.add_argument('--dir', type=Path, help='Custom parent directory for both skills')
    parser.add_argument('--dry-run', action='store_true', help='Preview without writing')
    args = parser.parse_args()
    if (args.action == 'rollback') != (args.skills_zip is not None):
        parser.error('Use rollback with --skills-zip PATH to the v0.9.2 skills ZIP.')
    root = (args.dir or Path.home() / AGENTS[args.agent] / 'skills').expanduser().absolute()
    print(f'PraxisLint {PRODUCT_VERSION} · Catalog {VERSION} · Python {sys.version.split()[0]}')
    print('Skills directory:', root)
    if sys.version_info < (3, 10):
        parser.error('Use Python 3.10 or later.')
    limited = False
    if args.action == 'doctor':
        try:
            git = subprocess.run(['git', '--no-lazy-fetch', '--version'], check=True,
                                 capture_output=True, text=True, timeout=10)
            print(git.stdout.strip(), 'supports --no-lazy-fetch')
        except (OSError, subprocess.SubprocessError):
            print('Git snapshot commands unavailable. Upgrade Git for --no-lazy-fetch or review manually.')
            limited = True
        print('Filesystem checks only. Confirm discovery in a new agent session.')
    try:
        items = kit()
        print('Catalog, skills and references OK.')
        manage(root, args.action, items, args.dry_run, args.skills_zip)
    except (ValueError, OSError, SyntaxError, BadZipFile, KeyError) as error:
        print(f'PraxisLint: {error}', file=sys.stderr)
        print('Check permissions, kit integrity and destination. See docs/start.md.', file=sys.stderr)
        return 1
    return int(limited)
