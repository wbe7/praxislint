"""Offline installation of two complete skills from the current trusted kit."""
import argparse
import hashlib
from io import BytesIO
import json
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


V093 = ('0e6edaae9c4b6b942359d4119b6e72e1a819f14c4d7495186900e0c5d0ef4bc6',
        'b7542f1bdd6a8c82d6482883d3b819dd467ea22223775495b677336fa0b1456e')
V093_MARK = b'PraxisLint 0.9.3\n'
V093_ZIP = '56059a7f4a27ee4bebbc1e7597f81b508d3efe475f5e04fae3d2d92e57d0b1aa'


V094 = ('4c09bb8bf1e59d5537f7238f525e0c22616fb4474128bb6f1a68c8ff755513f0',
        'ab42680b3c23c0a32eeb606b30b90f45480fdde500038a013e08921261ffd0b6')
V094_MARK = b'PraxisLint 0.9.4\n'
V094_ZIP = 'bbe29f4233fa1a42675dce7827a65d61aa746cd9e0db1562dee98d85b9bcb336'

V095 = ('4d991623b3af75d99a3be8a7eee51ddfb9bc6702ad5e3874334ab8bcbfa09b8a',
        '44630d0d9b041bbcf457c0d0489c9569ffe6ea04e97f77c2dfbf359e58eaa51d')
V095_MARK = b'PraxisLint 0.9.5\n'
V095_ZIP = '3ecbbbbbfac6f97a9c11807b5ada075cbfc958f6dc6371c942d84258ae9f2bad'

# Exact local predecessors. The receipt alone is insufficient.
V096 = ('2993ceb45403bd42995cd8043da3ccc38574343fe11fa89a8336766a7f6c743d',
        'd8c15b943a9ae820f220157d6f573a92baa378b239f00f6f7b0555f4b49da05c')
V096_MARK = b'PraxisLint 0.9.6\n'
V096_ZIP = '44177fb2e0b953af3c8dd77880a7a86d2c52a7bcf915f9d87b0bdbaf0ce58bde'


V097 = ('cb50c33b1e5cf1b34148f0a235bbbedd07a6cd430a873aadb39f773031181b2e',
        '11fea5994d28eb3848c8739e1415f8027906fd2995d4f455a028c955aef443a3')
V097_MARK = b'PraxisLint 0.9.7\n'
V097_ZIP = '181715e6281c22f3269383304df34da06c4d184d6b9b97447a7a457b99e40209'


V098 = ('ee587cd6745ccf0054c864b1982baee96a35d0538eb7a481c39c7db8a468c037',
        'b859a569b17f1f53c94257d60e8510bf989b8ccdfadcdda4f11dbd2b0a53218b')
V098_MARK = b'PraxisLint 0.9.8\n'
V098_ZIP = 'c53e26fd04f9404ad93ff494a4f72da870677c8df55033accf40627e3f3dbb57'


V099 = ('fd25f74b52bf33c38ff4305da22b89f24f1fb9c744ad183df26a0586ced3b230',
        'fc36cd6bf94da9ebb888edc2e9962e1c8879bc26a50be2f7f7b6025976d1c04a')
V099_MARK = b'PraxisLint 0.9.9\n'
V099_ZIP = '322bdf1a5969657889c07301705d65280b3e8d2b702137c9f5e7120dc9a275fc'


V0910 = ('f708f2dd110af25ad2e97debb5e7e29042e9754133b3678babdf808defc0e344',
         'ce047ebf300c8103a80d03d570bfc518e5946d12ce8d3a98511372c768082bd7')
V0910_MARK = b'PraxisLint 0.9.10\n'
V0910_ZIP = '066b55138cdb2a6d372c621e14f5127a66741268126f157fc503c8a13cd6856d'


V0911 = ('79919776383a51c960842f40aab11493ef618d799dc59744d69dd844c495e4f5',
         '7f362c5fed7bc161b063984617f6ac296ee91bafd0e540536b83a8e611d63acc')
V0911_MARK = b'PraxisLint 0.9.11\n'
V0911_ZIP = '96a2bf9f3f2787f93c280c7292dc3302aa73cb1c065fe0fd4ed1a284423f63ea'


V0912 = ('4a092c382707c9a77fb2ad842517a192435cf2f045daf3741e7c3a265a97f93f',
         '0e38b92e4e86cec9f215e50ebdb68fc868171b618ed984ac43f4c5caab5b1873')
V0912_MARK = b'PraxisLint 0.9.12\n'
V0912_ZIP = 'eee039956c74b3882658a83dbdbac14b307d22410e3d2657dfc6b5fed7d084c1'


def rollback_items(path):
    check_type(path, False)
    data = path.read_bytes()
    versions = {V092_ZIP: (V092, V092_MARK), V093_ZIP: (V093, V093_MARK),
                V094_ZIP: (V094, V094_MARK),
                V095_ZIP: (V095, V095_MARK), V096_ZIP: (V096, V096_MARK),
                V097_ZIP: (V097, V097_MARK), V098_ZIP: (V098, V098_MARK),
                V099_ZIP: (V099, V099_MARK), V0910_ZIP: (V0910, V0910_MARK),
                V0911_ZIP: (V0911, V0911_MARK), V0912_ZIP: (V0912, V0912_MARK)}
    sha = hashlib.sha256(data).hexdigest()
    if sha not in versions:
        raise ValueError('Expected the exact v0.9.2, v0.9.3, v0.9.4, v0.9.5, v0.9.9, v0.9.10, v0.9.11, v0.9.12 or local 0.9.6/0.9.7/0.9.8 praxislint-skills.zip. Check its SHA-256.')
    with ZipFile(BytesIO(data)) as archive:
        return {k: archive.read(k) for k in archive.namelist()}, *versions[sha]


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
    elif (ROOT / 'REVISION').exists():
        raise ValueError('Missing CONTENTS.sha256. Extract the complete release again.')
    if (ROOT / 'catalog.html').read_text(encoding='utf8') != render():
        raise ValueError('Catalog mismatch. Restore the complete kit.')
    items = dict(bundle.files())
    if not manifest.exists() and (ROOT / 'skills').exists():
        bundle.check_tree(ROOT / 'skills', items)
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


def check_owner(root):
    # Vercel Skills CLI can track an ordinary copy with no symlinks or receipt.
    if root.name != 'skills' or root.parent.name != '.agents':
        return
    for path in (root.parent / '.skill-lock.json', root.parent.parent / 'skills-lock.json'):
        if not os.path.lexists(path):
            continue
        check_type(path, False)
        lock = json.loads(path.read_bytes())
        if not isinstance(lock, dict) or not isinstance(lock.get('skills'), dict):
            raise ValueError(f'Cannot verify skill ownership in {path}')
        if any(name in lock['skills'] for name in NAMES):
            raise ValueError('Managed by Skills CLI. Use skills list, update or remove. See docs/skills.md.')


def manage(root, action, items, preview, rollback_zip=None):
    if action != 'doctor':
        check_owner(root)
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
            raise ValueError(f'Rollback requires an unchanged managed {PRODUCT_VERSION} pair and a previous skills ZIP.')
        items, wanted, mark = rollback_items(rollback_zip)
        print('Verified', mark.decode().strip(), 'skills ZIP. After rollback use the matching CLI.')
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
    elif ((current == V0912 and marker in (None, V0912_MARK))
          or (current == V0911 and marker in (None, V0911_MARK))
          or (current == V0910 and marker in (None, V0910_MARK))
          or (current == V099 and marker in (None, V099_MARK))
          or (current == V098 and marker in (None, V098_MARK))
          or (current == V097 and marker in (None, V097_MARK))
          or (current == V096 and marker in (None, V096_MARK))
          or (current == V095 and marker in (None, V095_MARK))
          or (current == V094 and marker in (None, V094_MARK))
          or (current == V093 and marker in (None, V093_MARK))
          or (current == V092 and marker in (None, V092_MARK))
          or (current == PREVIOUS and marker in (None, PREVIOUS_MARK))
          or (current == LEGACY and marker is None)):
        kind = 'managed' if marker else 'manual'
        version = {V0912: '0.9.12', V0911: '0.9.11', V0910: '0.9.10', V099: '0.9.9', V098: '0.9.8', V097: '0.9.7', V096: '0.9.6',
                   V095: '0.9.5', V094: '0.9.4', V093: '0.9.3', V092: '0.9.2', PREVIOUS: '0.9.1', LEGACY: '0.9.0'}[current]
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
    parser.add_argument('--skills-zip', type=Path, help='Rollback only: verified v0.9.2, v0.9.3, v0.9.4, v0.9.5, v0.9.9, v0.9.10, v0.9.11, v0.9.12 or local 0.9.6/0.9.7/0.9.8 skills ZIP')
    target = parser.add_mutually_exclusive_group()
    target.add_argument('--agent', choices=AGENTS, default='codex', help='Default: codex')
    target.add_argument('--dir', type=Path, help='Custom parent directory for both skills')
    parser.add_argument('--dry-run', action='store_true', help='Preview without writing')
    args = parser.parse_args()
    if (args.action == 'rollback') != (args.skills_zip is not None):
        parser.error('Use rollback with --skills-zip PATH to the v0.9.2, v0.9.3, v0.9.4, v0.9.5, v0.9.9, v0.9.10, v0.9.11, v0.9.12 or local 0.9.6/0.9.7/0.9.8 skills ZIP.')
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
