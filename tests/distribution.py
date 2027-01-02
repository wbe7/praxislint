"""Exercise the exact release ZIP in a clean home, optionally migrating earlier releases."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def setup_example(kit, guide, profile, *, preview=False):
    """Run the published command for this OS with a local release URL."""
    profile.mkdir(exist_ok=True)
    env = dict(os.environ, HOME=str(profile), USERPROFILE=str(profile))
    shell, language, name = (('pwsh', 'powershell', 'install.ps1') if os.name == 'nt'
                             else ('sh', 'sh', 'install.sh'))
    block = guide.read_text(encoding='utf8').split('```' + language + '\n', 1)[1].split('```', 1)[0]
    url = 'https://github.com/wbe7/praxislint/releases/download/v0.9.13/'
    if block.count(url) != 1:
        raise AssertionError('Unexpected download location')
    command = profile / name
    command.write_text(block.replace(url, kit.as_uri() + '/'), encoding='utf8')
    cmd = [shell, '-NoProfile', '-File', command] if os.name == 'nt' else [shell, command]
    result = subprocess.run(cmd, cwd=profile, env=env, capture_output=True)
    expected = b'Preview only' if preview else b'Both skills match 0.9.13'
    assert result.returncode == 0 and expected in result.stdout, result
    assert (profile / '.local/share/praxislint/0.9.13/praxislint.py').is_file()
    assert (profile / '.agents/skills/praxislint-review/scripts/runner.py').is_file()


def skills_preview(root, home):
    """Exercise the published path guards offline. Replace npx with an argument printer."""
    windows = os.name == 'nt'
    lang = 'powershell' if windows else 'sh'
    script = home / ('preview.ps1' if windows else 'preview.sh')
    command = 'npx skills@1.13.1 add wbe7/praxislint -g -a codex --skill praxislint-review praxislint-init'
    stub = 'function npx { Write-Output ("npx " + ($args -join " ")) }' if windows else 'npx() { echo "npx $*"; }'
    shell = ['pwsh', '-NoProfile', '-File'] if windows else ['sh']
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    for file in (['docs/skills.md'] if windows else ['README.md', 'README.ru.md']):
        block = (root / file).read_text(encoding='utf8').split('```' + lang + '\n', 1)[1].split('```', 1)[0]
        assert block.count(command) == 1
        script.write_text(stub + '\n' + block, encoding='utf8')
        def preview():
            return subprocess.run([*shell, script], cwd=home, env=env, capture_output=True)
        result = preview()
        assert result.returncode == 0 and result.stdout.strip() == command.encode(), result
        for name in ('praxislint-review', 'praxislint-init', '.praxislint-installed', '.praxislint-lock'):
            item = home / '.agents/skills' / name
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_bytes(b'mine')
            result = preview()
            assert result.returncode and not result.stdout and item.read_bytes() == b'mine', result
            item.unlink()
    print('Skills CLI quick start and existing path guards OK')


def check(build, home, previous=None, managed=None, v092=None, v093=None, v094=None, v095=None, v096=None, v097=None,
          v098=None, *, v099=None, v0910=None, v0911=None, v0912=None):
    for line in (build / 'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ')
        assert hashlib.sha256((build / name).read_bytes()).hexdigest() == digest
    with ZipFile(build / 'praxislint.zip') as archive:
        assert archive.testzip() is None
        archive.extractall(home)
    root = home / 'praxislint'
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONUTF8='1')
    setup_example(build, root / 'docs/start.md', home / 'setup')
    dest = home / '.agents' / 'skills'
    skills_preview(root, home)
    dest.mkdir(parents=True, exist_ok=True)
    other = dest / 'unrelated'
    other.mkdir()
    notes = other / 'mine.txt'
    notes.write_bytes(b'mine')
    with ZipFile(build / 'praxislint-skills.zip') as skills:
        assert skills.testzip() is None
        for key in skills.namelist():
            assert (root / 'skills' / key).read_bytes() == skills.read(key)
    assert all('skill-templates' not in str(p) for p in root.rglob('SKILL.md'))

    def run(*args, data=b'', entry='praxislint.py', error=False, diagnostic=None):
        result = subprocess.run([sys.executable, '-B', entry, *args], cwd=root,
                                env=env, capture_output=True, input=data)
        if result.returncode != int(error):
            raise AssertionError((args, result.stdout, result.stderr))
        if diagnostic is not None:
            assert diagnostic in result.stderr, result.stderr
        return result.stdout.decode().replace('\r\n', '\n')

    print(run('--version').strip(), (root / 'REVISION').read_text().strip())
    assert '181 rules' in run('check')
    run('install', '--agent', 'codex', '--dry-run')
    assert list(dest.iterdir()) == [other]
    run('install', '--agent', 'codex')
    print(run('doctor'))
    run('install')
    run('update')
    assert (dest / 'praxislint-init/references/index.md').is_file()
    runner = dest / 'praxislint-review/scripts/runner.py'
    assert 'ARC-001' in run('explain', 'ARC-001', entry=runner)
    for lang in ('en', 'ru'):
        example = root / 'examples' / 'orders'
        source = (example / f'notes.{lang}.json').read_bytes()
        for ext, flag in [('md', '--markdown'), ('html', '--html')]:
            rendered = run('brief', flag, data=source, entry=runner)
            assert rendered.rstrip('\n') == (example / f'report.{lang}.{ext}').read_text(encoding='utf8').rstrip('\n')
    demo = root / 'examples/orders'
    comparison = run('drift', '--project', demo / 'project.json', '--previous', demo / 'before.json',
                     data=(demo / 'after.json').read_bytes())
    assert json.loads(comparison) == json.loads((demo / 'drift.json').read_bytes())
    plan = run('program', '--mode', 'exhaustive', '--preview',
               data=(root / 'examples/exhaustive.json').read_bytes())
    assert json.loads(plan)
    model = (root / 'examples/exhaustive.json').read_bytes()
    state = run('program', '--mode', 'exhaustive', '--limit', '0', data=model).encode()
    report = json.loads(run('program', '--export', data=state))
    assert report['coverageSummary']['unstarted'] > 0
    assert report == json.loads(run('program', '--export', data=state, entry=runner))
    assert json.loads(plan) == json.loads(run('program', '--mode', 'exhaustive', '--preview',
                                              data=model, entry=runner))
    assert 'inventory.stats.redacted' in run('map', '--help', entry=runner)
    preview = json.loads(run('program', '--conflicts', data=state))
    assert preview['provisional'] and 'snapshot' not in preview
    assert preview == json.loads(run('program', '--conflicts', data=state, entry=runner))
    run('uninstall')
    run('uninstall')
    assert list(dest.iterdir()) == [other] and notes.read_bytes() == b'mine'
    def snapshot():
        return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in [dest, *dest.rglob('*')]}

    if previous:
        assert hashlib.sha256(previous.read_bytes()).hexdigest() == (
            '4282a3b3743fae6b5bfa1d15ddb92956a4e1128223a1ccd2890bb848db0e9b7e')
        with ZipFile(previous) as archive:
            archive.extractall(dest)
        guide = dest / 'praxislint-init/SKILL.md'
        original = guide.read_bytes()
        guide.write_bytes(b'personal notes')
        run('update', error=True)
        assert guide.read_bytes() == b'personal notes'
        guide.write_bytes(original)
        run('update', '--dry-run')
        assert guide.read_bytes() == original
        run('update')
        run('doctor')
        run('uninstall')
        assert notes.read_bytes() == b'mine'
    if managed:
        with ZipFile(managed) as archive:
            assert hashlib.sha256(archive.read('praxislint/praxislint-skills.zip')).hexdigest() == (
                '5562da60b1d5c9db16f93bb86fe91381e353ec862edaf3f4720d1964b16a2bca')
            archive.extractall(home / 'previous')
        old = home / 'previous/praxislint/praxislint.py'
        marker = dest / '.praxislint-installed'
        guide = dest / 'praxislint-init/SKILL.md'
        extra = guide.parent / 'personal.txt'
        neighbor = dest / 'notes.txt'
        neighbor.write_bytes(b'keep me')
        run('install', '--agent', 'codex', entry=old)
        assert marker.read_bytes() == b'PraxisLint 0.9.1\n'
        assert 'ARC-001' in run('explain', 'ARC-001', entry=runner)
        # Compare the same original notes across versions, before topics existed.
        legacy = (old.parent / 'examples/orders/notes.ru.json').read_bytes()
        baseline = json.loads(run('brief', data=legacy, entry=runner))
        model = (old.parent / 'examples/exhaustive.json').read_bytes()
        paused = run('program', '--pause', data=run(
            'program', '--mode', 'exhaustive', data=model, entry=old).encode(), entry=old).encode()

        for file, change in [(guide, b'edit'), (extra, b'mine'), (marker, b'unknown'), (guide, None)]:
            saved = file.read_bytes() if file.exists() else None
            if change is None:
                file.unlink()
            else:
                file.write_bytes(change)
            before = snapshot()
            run('update', error=True)
            assert snapshot() == before
            if saved is None:
                file.unlink()
            else:
                file.write_bytes(saved)
        before = snapshot()
        setup_example(build, root / 'docs/start.md', home, preview=True)
        assert 'managed installation 0.9.1' in run('update', '--dry-run')
        assert snapshot() == before
        run('update')
        assert 'Both skills match 0.9.13' in run('doctor')
        assert marker.read_bytes() == b'PraxisLint 0.9.13\n'
        assert 'ARC-001' in run('explain', 'ARC-001', entry=runner)
        assert json.loads(run('brief', data=legacy, entry=runner)) == baseline
        assert 'id="tasks"' in run('brief', '--html', data=legacy, entry=runner)
        before = snapshot()
        run('update')
        assert snapshot() == before
        run('uninstall')
        assert set(dest.iterdir()) == {neighbor, other}
        assert neighbor.read_bytes() == b'keep me' and notes.read_bytes() == b'mine'
        run('program', '--resume', '--revision', 'a'*40, '--expect-map',
            old.parent / 'examples/exhaustive.json', data=paused, entry=old)
        neighbor.unlink()
        with ZipFile(old.parent / 'praxislint-skills.zip') as archive:
            archive.extractall(dest)
        assert 'manual installation 0.9.1' in run('update')
        run('doctor')
        run('uninstall')
        print('Managed and manual v0.9.1 migration, unchanged JSON and old session OK')
    for latest, version, sha in (
            (v092, '0.9.2', 'e07c98b4e5414c3fed67b80388ab32a3db1be487853c1b86b12145516c580acc'),
            (v093, '0.9.3', '1ebe861b26ffe73703c45213d4722f2e87c0112ea69849904174b03208e80d80'),
            (v094, '0.9.4', '308befc04a1af08ef9968047611c4117ea02396bded77851a396da40c953afcd'),
            (v095, '0.9.5', '085c6c47d2904c8731b5f3e3110fe4fdb5fd87ae2f4e5d21a08cce0ddc7ac762'),
            (v096, '0.9.6', '109f67f5bc6a07d07b9e32831f10e0c99f2e8253dfd1aed866f19752c8170b5e'),
            (v097, '0.9.7', '8e96fde39d2e58fde5452679447279dff064ecf042891f153d9cf8c69fb93c5a'),
            (v098, '0.9.8', '93af6d0dc7458fb0136e2694206eae700e4db7da87dccb64dbc58cc45d9049b5'),
            (v099, '0.9.9', 'ce1dd79ceded4347e1b8d7168da01d7409a25de57b5b3853661692ea49640385'),
            (v0910, '0.9.10', 'ccc21afa40822eb450008353cb82c6074d4223c56ff5ffa54352abceba4ecced'),
            (v0911, '0.9.11', '77a0224ca7da90ee08e3caedda198207ca267905789d70d967381f81f74ca852'),
            (v0912, '0.9.12', 'bb13dcc80f90972f81b95f73ad0b92a7ee0bd4dddc20351a8d46e94544a8b0ec')):
        if not latest:
            continue
        assert hashlib.sha256(latest.read_bytes()).hexdigest() == sha
        with ZipFile(latest) as archive:
            archive.extractall(home / version)
        old = home / version / 'praxislint/praxislint.py'
        old_zip = old.parent / 'praxislint-skills.zip'
        run('install', entry=old)
        checkpoint = run('program', '--mode', 'exhaustive', '--pause',
                         data=(old.parent / 'examples/exhaustive.json').read_bytes(), entry=old).encode()
        # An installation upgrade does not migrate an audit to a different catalog.
        original = json.loads(run('program', '--export', data=checkpoint, entry=old))
        assert original['completion'] == 'PAUSED'
        if json.loads(checkpoint)['digest'] == json.loads(run('explain', 'ARC-001'))['digest']:
            assert json.loads(run('program', '--export', data=checkpoint))['completion'] == 'PAUSED'
        else:
            run('program', '--export', data=checkpoint, error=2, diagnostic=b'Changed catalog')
        before = snapshot()
        assert f'managed installation {version}' in run('update', '--dry-run')
        assert before == snapshot()
        run('update')
        run('doctor')
        assert 'auto-continue' in run('program', '--help', entry=runner)
        run('rollback', '--skills-zip', root / 'praxislint-skills.zip', error=True)
        guide = dest / 'praxislint-init/SKILL.md'
        original = guide.read_bytes()
        guide.write_bytes(b'custom')
        run('rollback', '--skills-zip', old_zip, error=True)
        assert guide.read_bytes() == b'custom'
        guide.write_bytes(original)
        before = snapshot()
        run('rollback', '--skills-zip', old_zip, '--dry-run')
        assert snapshot() == before
        assert 'Both skills match 0.9.13' in run('doctor')
        run('rollback', '--skills-zip', old_zip)
        assert f'Both skills match {version}' in run('doctor', entry=old)
        run('program', '--resume', data=checkpoint, entry=old)
        run('update')
        run('uninstall')
        with ZipFile(old_zip) as archive:
            archive.extractall(dest)
        before = snapshot()
        assert f'manual installation {version}' in run('update', '--dry-run')
        assert snapshot() == before
        assert f'manual installation {version}' in run('update')
        run('doctor')
        run('uninstall')
        assert notes.read_bytes() == b'mine'
        print(f'Managed and manual v{version} migration, downgrade safeguards and rollback OK')
    (root / 'skills/praxislint-init/references/index.md').unlink()
    run('install', error=True)
    assert list(dest.iterdir()) == [other]
    print('Clean install, reports, safeguards and uninstall OK')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('earlier', nargs='*', type=Path, help='Ordered ZIPs from 0.9.0 through 0.9.8')
    parser.add_argument('--v099', type=Path, help='Full 0.9.9 ZIP for upgrade and rollback tests')
    parser.add_argument('--v0910', type=Path, help='Full 0.9.10 ZIP for upgrade and rollback tests')
    parser.add_argument('--v0911', type=Path, help='Full 0.9.11 ZIP for upgrade and rollback tests')
    parser.add_argument('--v0912', type=Path, help='Full 0.9.12 ZIP for upgrade and rollback tests')
    args = parser.parse_args()
    if len(args.earlier) > 9:
        parser.error('Pass newer ZIPs with --v099, --v0910, --v0911 or --v0912')
    with TemporaryDirectory(prefix='PraxisLint пример ') as tmp:
        check(args.build.resolve(), Path(tmp).resolve(), *(p.resolve() for p in args.earlier),
              v099=args.v099.resolve() if args.v099 else None,
              v0910=args.v0910.resolve() if args.v0910 else None,
              v0911=args.v0911.resolve() if args.v0911 else None,
              v0912=args.v0912.resolve() if args.v0912 else None)
