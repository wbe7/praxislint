"""Only synthetic skills and temporary paths. No agent configuration is read."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import manage


class Installation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / 'Проверка skills'
        self.items = {name + '/SKILL.md': name.encode() for name in manage.NAMES}
        self.first = self.dest / manage.NAMES[0] / 'SKILL.md'

    def call(self, verb, preview=False):
        manage.manage(self.dest, verb, self.items, preview)

    def test_refuse_unowned_or_modified(self):
        self.call('install', True)
        self.assertFalse(self.dest.exists())
        self.call('install')
        self.first.write_bytes(b'my changes')
        for verb in ('update', 'install', 'doctor', 'uninstall'):
            with self.assertRaises(ValueError):
                self.call(verb)
            self.assertEqual(self.first.read_bytes(), b'my changes')

    def test_skills_cli_ownership(self):
        self.dest = self.dest / '.agents/skills'
        self.call('install')
        before = manage.inventory(self.dest)
        for path in (self.dest.parent / '.skill-lock.json', self.dest.parent.parent / 'skills-lock.json'):
            path.write_bytes(b'{"skills":{"praxislint-review":{}}}')
            for verb in ('install', 'update', 'rollback', 'uninstall'):
                with self.assertRaisesRegex(ValueError, 'Skills CLI'):
                    self.call(verb)
            self.assertEqual(manage.inventory(self.dest), before)
            path.write_bytes(b'{"skills":{"other":{}}}')
        self.call('uninstall')

    def test_no_manual_uninstall(self):
        self.call('install')
        (self.dest / manage.RECEIPT).unlink()
        with self.assertRaises(ValueError):
            self.call('uninstall')
        self.assertTrue(self.first.exists())

    def test_no_deletion_through_a_link(self):
        self.call('install')
        other = self.dest / 'personal.md'
        self.first.rename(other)
        try:
            self.first.symlink_to(other)
        except OSError:
            self.skipTest('Host does not permit symbolic links')
        with self.assertRaises(ValueError):
            self.call('uninstall')
        with self.assertRaises(ValueError):
            self.call('update')
        self.assertTrue(self.first.is_symlink())
        self.assertTrue(other.exists())

    def test_failed_second_swap_restores_original_pair(self):
        self.call('install')
        self.exercise_rollback(None)

    def test_failed_managed_upgrade_restores_receipt_and_pair(self):
        self.call('install')
        self.exercise_rollback(manage.PREVIOUS_MARK)

    def exercise_rollback(self, marker):
        receipt = self.dest / manage.RECEIPT
        if marker:
            receipt.write_bytes(marker)
        else:
            receipt.unlink()
        old = manage.inventory(self.dest)
        self.items = {k: b'updated' for k in self.items}
        rename = Path.rename

        def fail(path, target):
            if path.parent.name == 'new' and path.name == manage.NAMES[1]:
                raise OSError('simulated update error')
            return rename(path, target)

        with patch.object(manage, 'PREVIOUS' if marker else 'LEGACY', old), patch.object(Path, 'rename', fail):
            with self.assertRaisesRegex(OSError, 'simulated'):
                self.call('update')
        self.assertEqual(manage.inventory(self.dest), old)
        self.assertEqual(manage.receipt(self.dest), marker)
        expected = set(manage.NAMES) | ({manage.RECEIPT} if marker else set())
        self.assertEqual(set(p.name for p in self.dest.iterdir()), expected)

    def test_extra_files_and_empty_directories_are_not_owned(self):
        self.call('install')
        extra = self.first.parent / 'notes'
        extra.mkdir()
        for item in (None, b'notes'):
            if item:
                (extra / 'private').write_bytes(item)
            with self.assertRaises(ValueError):
                self.call('uninstall')
            self.assertTrue(extra.exists())

    def test_failed_explicit_rollback_preserves_current_pair(self):
        self.call('install')
        current = manage.inventory(self.dest)
        older = {k: b'previous version' for k in self.items}
        expected = tuple(manage.digest({'SKILL.md': b'previous version'}) for _ in manage.NAMES)
        original = Path.rename

        def fail(path, target):
            if path.parent.name == 'new' and path.name == manage.RECEIPT:
                raise OSError('receipt unavailable')
            return original(path, target)

        with patch.object(manage, 'rollback_items', return_value=(
                older, expected, manage.V092_MARK)), patch.object(Path, 'rename', fail):
            with self.assertRaisesRegex(OSError, 'receipt unavailable'):
                manage.manage(self.dest, 'rollback', self.items, False, Path('previous.zip'))
        self.assertEqual(manage.inventory(self.dest), current)
        self.assertEqual(manage.receipt(self.dest), manage.MARK)
