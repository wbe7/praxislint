"""Recheck errors and labels should point to the exact evidence without copying it."""
from copy import deepcopy
from html import escape
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import backlog
from test_backlog import project, report
from test_backlog_p4 import check, custom, reviewed, run


CLI = Path(__file__).resolve().parents[1] / 'praxislint.py'


class RecheckGuidance(unittest.TestCase):
    def test_cli_names_missing_member_without_printing_evidence(self):
        a, b = reviewed(), custom()
        base = run('v1', None, a, b)
        main, member = base['rootCauseGroups'][0]['keys']
        merge = {'into': main, 'from': [member], 'reason': 'one dispatch guard'}
        board = run('v2', base, a, b, merges=[merge])
        proof = check(board['items'][0])
        proof['checks'][0]['observed'] = 'local observation'
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'previous.json').write_text(json.dumps(board), encoding='utf8')
            (root/'project.json').write_text(json.dumps(project(rechecks=[proof])), encoding='utf8')
            result = subprocess.run([sys.executable, '-B', CLI, 'backlog', '--project', 'project.json',
                                     '--previous', 'previous.json'], cwd=tmp, capture_output=True,
                                    input=json.dumps(dict(report(), revision='v3')), text=True)
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        for part in (main, member, 'missing=1', 'extra=0', '--previous', 'items[0].evidence[1]'):
            self.assertIn(part, result.stderr)
        for value in ('one event', 'local observation', 'test-log:8', proof['content']):
            self.assertNotIn(value, result.stderr)
        proof['checks'].append(dict(proof['checks'][0], backlogKey=member, source='other.log:1'))
        self.assertEqual(run('v3', board, rechecks=[proof])['comparison']['fixed'], [proof])

    def test_original_index_before_and_after_gap(self):
        board = run('v1', None, reviewed(), reviewed(key='F2.1', acceptance='a second condition'))
        proof = check(board['items'][0])
        # The stored criteria are sorted, the original observations are not.
        for previous, where in [(board, 'items[0].evidence[1]'),
                                (run('v2', board), 'history.absent[0].criteria[0]')]:
            with self.assertRaises(ValueError) as err:
                run('v3', previous, rechecks=[proof])
            self.assertIn(where, str(err.exception))
            self.assertNotIn('a second condition', str(err.exception))

    def test_stale_and_extra_are_distinct_and_do_not_echo_values(self):
        board = run('v1', None, reviewed())
        proof = check(board['items'][0])
        extra = dict(proof['checks'][0], acceptance='extra raw value', backlogKey='I-unsolicited')
        for override, expected in [({'revision': 'old raw value'}, 'revision'),
                                   ({'content': 'past raw value'}, 'content'),
                                   ({'checks': proof['checks'] + [extra]}, 'missing=0, extra=1')]:
            with self.assertRaises(ValueError) as err:
                run('v3', board, rechecks=[dict(proof, **override)])
            self.assertIn(proof['key'], str(err.exception))
            self.assertIn(expected, str(err.exception))
            self.assertNotIn('raw value', str(err.exception))
            if 'checks' in override:
                self.assertIn('checks[1]', str(err.exception))
                self.assertNotIn('I-unsolicited', str(err.exception))

    def test_fixed_title_is_escaped_and_requires_unique_history(self):
        title = 'Guard <tag> & ``code``\n# heading'
        board = run('v1', None, reviewed(cause=title))
        proof = check(board['items'][0])
        fixed = run('v3', run('v2', board), rechecks=[proof])
        original = deepcopy(fixed)
        for render in (backlog.markdown, backlog.brief):
            line, = [s for s in render(fixed).splitlines() if '**Устранено**' in s]
            self.assertIn('Guard <tag>', line)
            self.assertIn(r'\n# heading', line)
            self.assertIn('```', line)
        self.assertIn(escape(title), backlog.html(fixed))
        self.assertNotIn('<tag>', backlog.html(fixed))
        self.assertEqual(fixed, original)
        legacy = deepcopy(fixed)
        del legacy['comparison']['fixed'][0]['content']
        self.assertNotIn('Guard', backlog.brief(legacy))
        last, = fixed['history']['absent']
        for history in [None, {}, {'absent': [dict(last, content='other')]},
                        {'absent': [dict(last, key='I-unrelated')]},
                        {'absent': [dict(last, title=None)]},
                        {'absent': [last, dict(last, title='Unrelated')]}]:
            data = dict(fixed, history=history)
            if history is None:
                del data['history']
            for render in (backlog.brief, backlog.markdown, backlog.html):
                output = render(data)
                self.assertIn(proof['key'] + ' · v3', output)
                self.assertNotIn('Guard', output)
                self.assertNotIn('Unrelated', output)

    def test_help_identifies_stdin_and_previous(self):
        for action, source in [('backlog', 'program --export'), ('brief', 'praxislint-notes-1')]:
            out = subprocess.check_output([sys.executable, '-B', CLI, action, '--help'], text=True)
            help_text = ' '.join(out.split())
            for part in ('stdin', source, '--previous', 'praxislint-backlog-1'):
                self.assertIn(part, help_text)
