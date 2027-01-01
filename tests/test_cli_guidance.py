"""Registration boundaries and read-only comparisons at a limited checkpoint."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import backlog
import discovery
from program import program
from test_program import answer
from test_waves import plan


def cli(*args, data=None):
    doc = json.dumps(data) if data is not None else None
    return subprocess.check_output([sys.executable, '-B', Path(discovery.__file__).with_name('praxislint.py'),
                                    *args], input=doc, text=True)


class MapHelp(unittest.TestCase):
    def test_help_and_redacted_control(self):
        with TemporaryDirectory() as folder:
            def git(*args):
                return subprocess.check_output(['git', '-C', folder, *args], text=True).strip()
            git('init', '-q')
            for route, named in [('/password-reset', False), ('/topic-reset', True)]:
                root = Path(folder)
                (root/'routes.go').write_text(f'r.POST("{route}", handle)\n', encoding='utf8')
                package = dict(scripts=dict(start='first-body', build='second-body'))
                if named:
                    package['bin'] = {'tile-view': 'bin/view.js'}
                (root/'package.json').write_text(json.dumps(package), encoding='utf8')
                git('add', 'package.json', 'routes.go')
                git('-c', 'user.name=test', '-c', 'user.email=t@example.org', 'commit', '-qm', 'sample')
                output = cli('map', folder, git('rev-parse', 'HEAD'), '--registrations')
                for hidden in ('first-body', 'second-body', '/password-reset'):
                    self.assertNotIn(hidden, output)
                inventory = json.loads(output)['inventory']
                self.assertEqual(inventory['stats'].get('redacted', 0), int(not named))
                self.assertCountEqual([e['label'] for e in inventory['entries']],
                                      ['POST /topic-reset', 'tile-view'] if named else [])
        help_text = ' '.join(cli('map', '--help').split())
        for word in ('package.json', 'bin', 'scripts', 'start', 'build', 'manually',
                     'redacted', 'independent', 'gap'):
            self.assertIn(word, help_text)


def limited(case=True):
    m = plan(1)
    m['inventory']['entries'][0].update(surface='command', label='format', source='cli.py:1')
    m['inventoryDigest'] = discovery.fingerprint(m['inventory'])
    m['audit']['operations'][0].update(operation='format', component='cli', risk='low',
                                      source='cli.py:1', reason='stdout only', effect='print identifier')
    state = program(m, mode='exhaustive', limit=2, width=1, project=dict(id='formatter'))
    state = program(state, [answer(state['jobs'][0])])
    reply = answer(state['jobs'][0])
    checks = [dict(id='DEV-007', aspect='trim', status='PASS', source='cli.py:2 trims spaces')]
    if case:
        checks.append(dict(id='DEV-007', aspect='case', status='FAIL', source='cli.py:3 preserves case',
                           priority='P1', category='defect', cause='case conversion missing',
                           consequence='identifier rejected by reader', fix='lowercase trimmed text',
                           acceptance='spaced A yields a and lowercase a stays a'))
    reply['subjects'][0].update(target='format', facts=dict(machineout=True, cli=True),
                                source='guide.md:1 trimmed lowercase identifiers', checks=checks)
    return program(state, [reply])


class LimitedWorksheet(unittest.TestCase):
    def test_compare_without_binding_or_verdicts(self):
        state = limited()
        frozen = deepcopy(state)
        sheet = json.loads(cli('program', '--conflicts', data=state))
        self.assertEqual(state['status'], 'limited')
        self.assertIs(sheet['provisional'], True)
        self.assertNotIn('snapshot', sheet)
        self.assertEqual([r['aspect'] for r in sheet['checks']], ['trim', 'case'])
        for n, row in enumerate(sheet['checks'], 1):
            self.assertEqual(set(row), {'key','id','scope','target','paths','source','aspect'})
            self.assertEqual(row['key'], f'F2.{n}')
            self.assertEqual(row['paths'], ['E1'])
            self.assertIn(f'cli.py:{n+1}', row['source'])
        self.assertEqual(program(state, conflicts=True), sheet)
        self.assertEqual(state, frozen)
        self.assertEqual(program(limited(False), conflicts=True)['checks'], [])
        with self.assertRaises(ValueError):
            program(dict(state, seal='stale'), conflicts=True)
        pending = program(state, extend=1)
        job, = pending['jobs']
        self.assertEqual(job['role'], 'verify')
        with self.assertRaises(ValueError):
            program(pending, conflicts=True)
        later = program(pending, [dict(token=job['token'], unavailable='no reviewer')])
        self.assertEqual(program(later, conflicts=True), sheet)
        for checkpoint in (state, later):
            report = program(checkpoint, report=True)
            self.assertEqual(report['conflicts'], 1)
            self.assertEqual([c['reportedStatus'] for c in report['checks']], ['PASS','FAIL'])
            self.assertTrue(all(c['status']=='UNKNOWN' and c['decision']=='disputed'
                                for c in report['checks']))
            self.assertFalse(backlog.build(report, dict(id='formatter'))['items'])
            with self.assertRaisesRegex(ValueError, 'Finish the program'):
                program(checkpoint, bind=dict(snapshot=checkpoint['seal'], groups=[]))
        final = program(later, extend=40)
        while final['jobs']:
            final = program(final, [answer(j) for j in final['jobs']])
        fresh = program(final, conflicts=True)
        self.assertEqual(final['status'], 'stopped')
        self.assertNotIn('provisional', fresh)
        self.assertNotEqual(fresh['snapshot'], state['seal'])
        with self.assertRaises(ValueError):
            program(final, bind=sheet)
        with self.assertRaisesRegex(ValueError, 'Wrong reconciliation snapshot'):
            program(final, bind=dict(snapshot=state['seal'], groups=[]))
