import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import bundle


class Bundle(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / 'bundle.zip'
        self.items = dict(bundle.files())

    def test_public_tree_matches_archive(self):
        bundle.check_tree(bundle.ROOT / 'skills', self.items)
        root = self.output.parent / 'skills'
        bundle.check_tree(root, self.items, sync=True)
        path = root / bundle.INIT / 'SKILL.md'
        for alter in (lambda: path.write_bytes(b'stale'), path.unlink):
            alter()
            with self.assertRaisesRegex(ValueError, 'Stale'):
                bundle.check_tree(root, self.items)
            bundle.check_tree(root, self.items, sync=True)
            bundle.check_tree(root, self.items)
        extra = root / 'mine.md'
        extra.write_bytes(b'mine')
        for sync in (False, True):
            with self.assertRaisesRegex(ValueError, 'Unexpected'):
                bundle.check_tree(root, self.items, sync=sync)
            self.assertEqual(extra.read_bytes(), b'mine')

    def test_reproducible_archive(self):
        bundle.build(self.output)
        original = self.output.read_bytes()
        with ZipFile(self.output) as archive:
            self.assertEqual(archive.namelist(), sorted(self.items))
            self.assertIsNone(archive.testzip())
            for name, data in self.items.items():
                self.assertEqual(archive.read(name), data)
        bundle.build(self.output)
        self.assertEqual(original, self.output.read_bytes())

    def test_each_skill_is_independent(self):
        _, _, rules, _ = bundle.load()
        for skill in (bundle.INIT, bundle.REVIEW):
            isolated = {name.removeprefix(skill + '/'): data.decode()
                        for name, data in self.items.items() if name.startswith(skill + '/')}
            self.assertIn('LICENSE', isolated)
            for path, text in isolated.items():
                if path.endswith('.md'):
                    for link in re.findall(r'\]\(([^)]*)\)', text):
                        if not link.startswith('https://'):
                            self.assertIn(str(Path(path).parent / link), isolated)
            index = isolated['references/index.md']
            self.assertIn(bundle.digest(), index)
            facts, events = index.split('## События\n')
            for row in rules:
                key = row['id']
                area = key.split('-')[0]
                section = isolated[f'references/{area}.md']
                marker = f'**{key}**' if skill == bundle.INIT else f'## {key}'
                self.assertEqual(section.count(marker + '\n'), 1)
                entry = section.split(marker)[1].split('\n\n')
                self.assertIn(row['kind'], entry[1])
                self.assertIn(f"`{row['events']}`", entry[1])
                self.assertEqual(entry[2:4], [row['requirement'], row['check']])
                for level in bundle.LEVELS:
                    if row[level] != '-':
                        self.assertIn(f"{level.upper()} `{row[level]}`", entry[1])
                        for fact in re.split('[+,]', row[level]):
                            self.assertIn(key, facts.split(f'- `{fact}` ')[1].splitlines()[0].split())
                for event in row['events'].split(','):
                    self.assertIn(key, events.split(f'- `{event}` ')[1].splitlines()[0].split())

    def test_delivery_examples_are_reachable_offline(self):
        for skill in (bundle.INIT, bundle.REVIEW):
            refs = skill + '/references/'
            delivery = self.items[refs + 'DEL.md'].decode()
            self.assertIn('](profile.md)', delivery)
            self.assertIn('Required resource', self.items[refs + 'profile.md'].decode())
            if skill == bundle.REVIEW:
                self.assertIn('](drift.md)', delivery)
                drift = self.items[refs + 'drift.md'].decode()
                for title in ('Повторная приёмка поставки', 'Rechecking a delivery',
                              'Compose', 'Kubernetes'):
                    self.assertIn(title, drift)
            else:
                self.assertNotIn('](drift.md)', delivery)

    def test_manifest_contract(self):
        for missing in ('praxislint-review/SKILL.md', 'praxislint-init/agents/openai.yaml',
                        'praxislint-init/SKILL.md', 'praxislint-review/references/policy.md'):
            items = self.items.copy()
            del items[missing]
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                bundle.validate(items)
        for key, data in [
            ('praxislint-init/agents/openai.yaml', b'policy:\n  allow_implicit_invocation: true'),
            ('praxislint-review/SKILL.md', self.items['praxislint-init/SKILL.md']),
            ('praxislint-init/references/profile.md', b'[bad](../../praxislint-review/SKILL.md)'),
            ('praxislint-review/references/report.md', b'[bad](missing.md)'),
            ('praxislint-init/references/extra.md', b'extra'),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                bundle.validate({**self.items, key: data})

    def test_errors_preserve_last_good_archive(self):
        bundle.build(self.output)
        original = self.output.read_bytes()
        for fn in ('load', 'verify'):
            with patch.object(bundle, fn, side_effect=ValueError(fn)), self.assertRaisesRegex(ValueError, fn):
                bundle.build(self.output)
            self.assertEqual(self.output.read_bytes(), original)
            self.assertEqual(list(self.output.parent.iterdir()), [self.output])

    def test_missing_skill_sources_abort_build(self):
        root = self.output.parent / 'source'
        shutil.copytree(bundle.ROOT / 'skill-templates', root / 'skill-templates')
        shutil.copytree(bundle.ROOT / 'docs', root / 'docs')
        shutil.copyfile(bundle.ROOT / 'LICENSE', root / 'LICENSE')
        bundle.build(self.output)
        original = self.output.read_bytes()
        for path in ('praxislint-review/SKILL.md.in', 'praxislint-init/agents/openai.yaml'):
            src = root / 'skill-templates' / path
            src.unlink()
            with patch.object(bundle, 'ROOT', root), self.assertRaises(FileNotFoundError):
                bundle.build(self.output)
            self.assertEqual(self.output.read_bytes(), original)
            shutil.copyfile(bundle.ROOT / 'skill-templates' / path, src)

    def test_detects_corrupt_staged_content(self):
        with ZipFile(self.output, 'w') as archive:
            for name, data in sorted(self.items.items()):
                archive.writestr(name, data + b' ')
        with self.assertRaises(ValueError):
            bundle.verify(self.output, self.items)
