"""Pin both endpoints of a local PR. Never run code from either tree."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import bundle
import evidence
import quick
import test_evidence


class Quick(unittest.TestCase):
    setUp = test_evidence.Evidence.setUp
    git = test_evidence.Evidence.git
    commit = test_evidence.Evidence.commit

    def test_only_tree_metadata(self):
        base = self.commit({'old.py': 'HiddenBody', 'guide.md': 'First', 'run': 'test'})
        self.commit({'guide.md': 'Intermediate', 'transient': 'HiddenBody'})
        (self.repo / 'run').chmod(0o755)
        self.git('update-index', '--chmod=+x', 'run')
        head = self.commit({'guide.md': 'First', 'old.py': None, 'new.py': 'HiddenBody',
                            'tests/test_a.py': 'HiddenTest', 'transient': None})
        (self.repo / 'guide.md').write_text('Dirty')
        (self.repo / 'new.py').unlink()
        scope = quick.prepare(self.repo, head, base)
        self.assertEqual(scope['comparison'], 'compared')
        paths = scope['paths']
        self.assertEqual(paths['sameContent'], [dict(before='old.py', after='new.py')])
        changes = {r['source']: r for r in paths['changes']}
        self.assertEqual(set(changes), {'old.py', 'new.py', 'run', 'tests/test_a.py'})
        self.assertEqual(changes['old.py']['status'], 'D')
        self.assertEqual(changes['new.py']['status'], 'A')
        self.assertEqual(changes['tests/test_a.py']['hints'], ['tests'])
        self.assertTrue(changes['run']['modeChanged'])
        self.assertNotIn('Hidden', json.dumps(scope))
        self.assertNotIn(str(self.repo), json.dumps(scope))

    def test_dependency_hint_for_single_file_changes(self):
        base = self.commit({'go.sum': 'old', 'web/package-lock.json': '{}'})
        for name in ('go.sum', 'web/package-lock.json'):
            with self.subTest(name=name):
                head = self.commit({name: 'HiddenBody'})
                scope = quick.prepare(self.repo, head, base)
                self.assertEqual(scope['comparison'], 'compared')
                self.assertEqual(scope['paths']['changes'], [
                    dict(source=name, status='M', hints=['dependencies'], modeChanged=False)])
                self.assertNotIn('report', scope)
                self.assertNotIn('HiddenBody', json.dumps(scope))
                self.assertNotIn('dependencies', evidence.path_kinds(name))
            base = head

    def test_dependency_hints_follow_visible_names_on_both_sides(self):
        base = self.commit({'go.sum': 'drop', 'web/package-lock.json': 'move',
                            'Cargo.lock': 'rename'})
        head = self.commit({'go.sum': None, 'web/package-lock.json': None,
                            'ui/package-lock.json': 'move', 'Cargo.lock': None,
                            'archive.lock': 'rename', 'vendor/go.sum': 'skip',
                            'secrets/uv.lock': 'skip'})
        paths = quick.prepare(self.repo, head, base)['paths']
        self.assertEqual(paths['filtered'], 2)
        self.assertEqual(paths['omitted'], 0)
        self.assertEqual({c['source']: (c['status'], c['hints']) for c in paths['changes']}, {
            'go.sum': ('D', ['dependencies']), 'web/package-lock.json': ('D', ['dependencies']),
            'ui/package-lock.json': ('A', ['dependencies']), 'Cargo.lock': ('D', ['dependencies']),
            'archive.lock': ('A', [])})
        self.assertEqual({(p['before'], p['after']) for p in paths['sameContent']},
                         {('web/package-lock.json', 'ui/package-lock.json'),
                          ('Cargo.lock', 'archive.lock')})

    def test_dependency_hints_use_known_basenames_and_keep_existing_hints(self):
        manifests = ('go.mod', 'package.json')
        locks = ('go.work.sum', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml',
                 'bun.lock', 'bun.lockb', 'deno.lock', 'uv.lock', 'poetry.lock', 'pdm.lock',
                 'Pipfile.lock', 'pylock.toml', 'Cargo.lock', 'Gemfile.lock', 'composer.lock',
                 'gradle.lockfile', 'packages.lock.json', 'Package.resolved', 'Podfile.lock',
                 'pubspec.lock', 'mix.lock', 'deploy/pnpm-lock.yaml', '.terraform.lock.hcl')
        other = ('edit.lock', 'build.sum', 'x-package-lock.json', 'go.sum.bak',
                 'docs/yarn.lock/readme.md', 'lock.json', 'docs/package-lock.json.md')
        base = self.commit({'README.md': 'start'})
        head = self.commit({name: 'placeholder' for name in manifests + locks + other})
        paths = quick.prepare(self.repo, head, base)['paths']
        hints = {c['source']: c['hints'] for c in paths['changes']}
        self.assertEqual({name for name, kinds in hints.items() if 'dependencies' in kinds},
                         set(manifests + locks))
        self.assertTrue(set(other) <= hints.keys())
        self.assertEqual(hints['deploy/pnpm-lock.yaml'], ['dependencies', 'deployment'])

    def test_partial_without_false_pair(self):
        base = self.commit({'a': 'same', 'b': 'same'})
        (self.repo / 'link').symlink_to('a')
        head = self.commit({'a': None, 'b': None, 'c': 'same', 'tokens/x': 'HiddenBody',
                            '.env': 'HiddenBody', 'odd\nname': 'HiddenBody'})
        result = quick.prepare(self.repo, head, base)
        self.assertEqual(result['comparison'], 'partial')
        self.assertEqual(result['paths']['filtered'], 4)
        self.assertEqual(result['paths']['sameContent'], [])
        with patch.object(evidence, 'MAX_CHANGES', 1):
            paths = quick.prepare(self.repo, head, base)['paths']
            self.assertEqual(paths['omitted'], 2)
            self.assertEqual(len(paths['changes']), 1)

    def test_git_metadata_and_punctuation(self):
        base = self.commit({'ok': 'text'})
        head = self.commit({'token+sample': 'X', 'token(sample)': 'X', 'guide (1).md': 'safe'})
        for sub in ['.git', '.git/objects', '.git/refs/heads']:
            with self.assertRaisesRegex(ValueError, 'root'):
                quick.prepare(self.repo / sub, head, base)
        paths = quick.prepare(self.repo, head, base)['paths']
        self.assertEqual(paths['filtered'], 2)
        self.assertEqual([c['source'] for c in paths['changes']], ['guide (1).md'])

    def test_no_base_is_not_an_empty_diff(self):
        head = self.commit({'sample': 'X'})
        scope = quick.prepare(self.repo, head)
        self.assertIsNone(scope['paths'])
        self.assertEqual(scope['comparison'], 'missing-base')
        with self.assertRaisesRegex(ValueError, 'without a base'):
            quick.report(scope, {})
        self.assertEqual(quick.prepare(self.repo, head, head)['paths']['changes'], [])

    def test_ancestor_commit_and_authorized_root(self):
        base = self.commit({'src/file': 'test'})
        head = self.commit({'src/file': 'other'})
        for invalid in ('', 'HEAD', '--help', '0'*64, self.git('rev-parse', 'HEAD:src/file')):
            with self.assertRaises(ValueError):
                quick.prepare(self.repo, head, invalid)
        with self.assertRaisesRegex(ValueError, 'ancestry'):
            quick.prepare(self.repo, base, head)
        with self.assertRaisesRegex(ValueError, 'root'):
            quick.prepare(self.repo / 'src', head, base)

    def test_novelty_and_stale_report(self):
        base = self.commit({'prices': 'once'})
        head = self.commit({'prices': 'twice'})
        scope = quick.prepare(self.repo, head, base)
        data = json.loads((bundle.ROOT / 'examples/report.json').read_text())
        data.update(base=base, revision=head, onlyNew=True)
        self.assertEqual(len(quick.report(scope, data)['report']['tasks']), 1)
        with self.assertRaisesRegex(ValueError, 'No visible changes'):
            quick.report(quick.prepare(self.repo, head, head), dict(data, base=head))
        for change in [dict(base='old'), dict(revision=base), dict(mode='audit'), dict(onlyNew=False)]:
            with self.assertRaises(ValueError):
                quick.report(scope, dict(data, **change))
        for op in data['operations']:
            for row in op['observations']:
                if row['status'] == 'FAIL':
                    row['comparison']['novelty'] = 'existing'
        result = quick.report(scope, data)['report']
        self.assertEqual(result['tasks'], [])
        self.assertEqual(len(result['omitted']), 2)

    def test_explicit_comparison_required_only_for_quick_failures(self):
        base = self.commit({'prices': 'once'})
        head = self.commit({'prices': 'twice'})
        data = json.loads((bundle.ROOT / 'examples/report.json').read_text())
        data.update(base=base, revision=head, onlyNew=True)
        failures = [row for row in data['operations'][0]['observations'] if row['status'] == 'FAIL']
        for row in failures:
            row['comparison']['novelty'] = 'unknown'
        cli = [sys.executable, bundle.ROOT / 'praxislint.py']
        cmd = [*cli, 'quick', '--repo', self.repo, '--revision', head, '--base', base, '--report']
        report = json.loads(subprocess.check_output(cmd, input=json.dumps(data).encode()))['report']
        self.assertEqual(report['tasks'], [])
        self.assertEqual([item['novelty'] for item in report['omitted']], ['unknown', 'unknown'])

        row = failures[-1]
        row['comparison'] = {'novelty': 'new'}
        partial = subprocess.run(cmd, input=json.dumps(data).encode(), capture_output=True)
        self.assertEqual(partial.returncode, 2)
        del row['comparison']
        payload = json.dumps(data).encode()
        ordinary = json.loads(subprocess.check_output([*cli, 'report'], input=payload))
        self.assertEqual(ordinary['omitted'], report['omitted'])
        missing = subprocess.run(cmd, input=payload, capture_output=True)
        self.assertEqual(missing.returncode, 2)
        self.assertFalse(missing.stdout)
        for field in ('comparison', 'before', 'change', 'after', 'novelty', 'unknown'):
            self.assertIn(field, missing.stderr.decode())

    def test_installed_skill_and_cli(self):
        base = self.commit({'config': 'original'})
        head = self.commit({'config': 'changed'})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle.build(root / 'kit.zip')
            with ZipFile(root / 'kit.zip') as kit:
                kit.extractall(root)
            for cmd in [[bundle.ROOT / 'praxislint.py'], ['-I', root / bundle.REVIEW / 'scripts/runner.py']]:
                out = subprocess.check_output([sys.executable, *cmd, 'quick', '--repo', self.repo,
                                               '--revision', head, '--base', base], cwd=tmp)
                self.assertEqual(json.loads(out), quick.prepare(self.repo, head, base))
                data = json.loads((bundle.ROOT / 'examples/report.json').read_text())
                data.update(base=base, revision=head, window=base + '..' + head, onlyNew=True)
                reviewed = subprocess.check_output(
                    [sys.executable, *cmd, 'quick', '--repo', self.repo, '--revision', head,
                     '--base', base, '--report'], cwd=tmp, input=json.dumps(data).encode())
                self.assertEqual(len(json.loads(reviewed)['report']['tasks']), 1)
