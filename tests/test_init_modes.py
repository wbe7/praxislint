"""Check the shipped instructions and exercise their example with Git, without a model."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import bundle


class InitModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entry = dict(bundle.files())[bundle.INIT + '/SKILL.md'].decode()
        _, cls.metadata, cls.body = entry.split('---', 2)
        cls.patch = cls.body.split('```diff\n')[1].split('```')[0].encode()

    def test_modes_before_inspection(self):
        intro = self.body.split('**До чтения проекта**')[0]
        for phrase in ('Preview (default)', 'on explicit request', 'Preview по умолчанию',
                       'по явному поручению', 'Apply', 'AGENTS.md'):
            self.assertIn(phrase, self.metadata)
        for phrase in ('Preview by default', 'в ответе', 'Не создавай и не меняй файлы',
                       'reply only', 'Apply only on explicit request', 'Apply только по явному поручению',
                       'Не запрашивай его повторно', 'Do not ask again', 'agreed scope',
                       'согласованный файл инструкций в указанной области'):
            self.assertIn(phrase, intro)

    def test_stop_conditions_and_recovery_in_both_languages(self):
        ru, en = self.body.split('## English')
        for left, right in (
            ('При конфликте оставь файл неизменным', 'On conflict leave the file unchanged'),
            ('Остановись при символической ссылке', 'Stop without writing on symlinks'),
            ('конкурирующей правке', 'concurrent edits'),
            ('неоднозначных или повреждённых маркерах', 'ambiguous or damaged markers'),
            ('CI, глобальные настройки, установленные навыки', 'CI, global settings, installed skills'),
            ('байты ручных строк', 'Preserve manual lines'),
            ('второй diff должен быть пустым', 'second diff must be empty'),
            ('обратный diff только по явному запросу', 'inverse only on explicit request'),
            ('при неизменном проверенном контексте', 'with unchanged verified context'),
        ):
            self.assertIn(left, ru)
            self.assertIn(right, en)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'AGENTS.md'
        self.original = ('<!-- praxislint:begin 0.2 -->\nСохрани формат отчёта.\n'
                         '<!-- praxislint:end -->\n').encode()
        self.path.write_bytes(self.original)

    def apply_example(self, *args, reject=False):
        result = subprocess.run(['git', 'apply', *args, '-'], cwd=self.path.parent,
                                input=self.patch, capture_output=True)
        self.assertEqual(result.returncode, 1 if reject else 0, result.stderr)

    def test_preview_apply_repeat_and_inverse(self):
        self.apply_example('--check')
        self.assertEqual(self.path.read_bytes(), self.original)
        self.apply_example()
        addition = next(line for line in self.body.splitlines() if line.endswith('(API-001).'))
        expected = self.original.replace(b'<!-- praxislint:end', (addition + '\n<!-- praxislint:end').encode())
        self.assertEqual(self.path.read_bytes(), expected)
        # The same hunk is already present. Only its inverse should match.
        self.apply_example('--check', reject=True)
        self.apply_example('--reverse', '--check')
        self.assertEqual(self.path.read_bytes(), expected)
        self.apply_example('--reverse')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_changed_context_blocks_forward_and_inverse_example(self):
        for args in [(), ('--reverse',)]:
            if args:
                self.path.write_bytes(self.original)
                self.apply_example()
            changed = self.path.read_bytes().replace('отчёта'.encode(), 'таблицы'.encode())
            self.path.write_bytes(changed)
            self.apply_example('--check', *args, reject=True)
            self.assertEqual(self.path.read_bytes(), changed)
