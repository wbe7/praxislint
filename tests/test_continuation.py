"""Public issue #8. No model calls, network access or user repositories."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import discovery
from program import program
from test_audit import practice
from test_flows import progress, respond
from test_waves import plan


def blank(job):
    if job['role'] == 'practice':
        reply = practice(job)
        reply['notes'] = {area: 'README.md:1 · No further scope evidence.' for area in job['areas']}
        return reply
    return dict(token=job['token'], subjects=[])


def drain(state):
    for _ in range(30):
        if not state['jobs']:
            return state
        state = program(state, [blank(j) for j in state['jobs']])
    raise AssertionError('Unbounded continuation')


class Continuation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

        def git(*args):
            return subprocess.check_output(['git', '-C', self.root, *args], text=True).strip()

        git('init', '-q')
        (self.root / 'normalize.py').write_text('import sys\nprint(sys.stdin.read().strip().lower())\n')
        (self.root / 'README.md').write_text('Normalize input and write to stdout.\n')
        git('add', '.')
        git('-c', 'user.name=test', '-c', 'user.email=t@example.org', 'commit', '-qm', 'fixture')
        self.rev = git('rev-parse', 'HEAD')
        self.plan = discovery.discover(self.root, self.rev)
        self.plan['audit']['operations'].append(dict(component='local', operation='normalize',
            entries=[], paths=['normalize'], source='normalize.py:2', risk='low', effect='stdout', reason='pure'))

    def start(self, **kw):
        return program(self.plan, mode='exhaustive', repo=str(self.root), width=8, **kw)

    def test_manual_and_bounded_automatic_from_same_map(self):
        stopped = drain(self.start(limit=48))
        self.assertEqual(stopped['status'], 'stopped')
        self.assertNotIn('autoContinue', stopped)
        report = program(stopped, report=True)
        self.assertEqual(report['completion'], 'INCOMPLETE')
        self.assertEqual(report['depthCoverage']['open'], ['U1P1'])
        self.assertEqual(report['continuation']['stopReason'], 'manual')
        self.assertIn('program --revisit-depth', report['continuation']['commands'])
        manual = program(stopped, revisit=True, expected_map=self.plan, expected_revision=self.rev)
        auto = program(stopped, auto_continue=5, expected_map=self.plan, expected_revision=self.rev)
        self.assertEqual(auto['jobs'], manual['jobs'])
        self.assertEqual(auto['history'], stopped['history'])
        result = drain(auto)
        direct = drain(self.start(limit=48, auto_continue=5))
        self.assertEqual(direct['autoContinue'], result['autoContinue'])
        self.assertEqual(program(direct, report=True)['continuation'], program(result, report=True)['continuation'])
        self.assertEqual(result, program(result))
        self.assertEqual(len(result['history']), len(stopped['history']) + 1)
        report = program(result, report=True)
        self.assertEqual(report['completion'], 'INCOMPLETE')
        self.assertEqual(report['continuation']['stopReason'], 'noProgress')
        with self.assertRaises(ValueError):
            program(result, auto_continue=10)

    def test_partial_evidence_pause_and_cap(self):
        s = self.start(auto_continue=2)
        while s['phase'] != 'recovery':
            self.assertTrue(s['jobs'])
            s = program(s, [blank(j) for j in s['jobs']])
        job, = s['jobs']
        proof = dict(paths=['U1P1'], stages=dict(entry=dict(at='normalize.py:2', note='stdin')))
        s = program(s, [dict(blank(job), traces=[proof])], pause=True)
        self.assertFalse(s['jobs'])
        self.assertEqual(program(s, report=True)['continuation']['stopReason'], 'paused')
        resumed = program(s, resume=True)
        job, = resumed['jobs']
        self.assertNotIn('entry', job['depth']['U1P1']['focus'])
        proof = dict(paths=['U1P1'], stages=dict(handler=dict(at='normalize.py:2', note='strip')))
        end = program(resumed, [dict(blank(job), traces=[proof])])
        r = program(end, report=True)
        self.assertEqual(r['continuation']['stopReason'], 'passLimit')
        self.assertEqual(r['continuation']['passes'], 2)
        self.assertIn('entry', r['depthCoverage']['paths']['U1P1']['observations'])

    def test_budget_unavailability_and_missing_inputs(self):
        used = len(drain(self.start())['history'])
        self.plan['budget'] = used
        limited = drain(self.start(auto_continue=3))
        r = program(limited, report=True)['continuation']
        self.assertEqual(r['stopReason'], 'budgetExhausted')
        self.assertFalse(r['commands'])
        self.assertEqual(limited['remaining'], 0)
        del self.plan['budget']
        s = self.start(auto_continue=3)
        job = s['jobs'][0]
        end = drain(program(s, [dict(token=job['token'], unavailable='offline')]))
        info = program(end, report=True)['continuation']
        self.assertEqual(info['stopReason'], 'unavailable')
        self.assertEqual(info['commands'], ['program --retry-unavailable'])
        plain = drain(program(self.plan, mode='exhaustive', auto_continue=3))
        info = program(plain, report=True)['continuation']
        self.assertEqual(info['stopReason'], 'noEligibleWork')
        self.assertFalse(info['commands'])
        self.assertIn('repoAtStart', info['missingPrerequisites'])

    def test_standalone_scenario_only(self):
        import test_chains
        saved = test_chains.ScenarioRecovery().checkpoint()
        before = program(saved, report=True)['scenarioCoverage']['results']
        s = program(saved, auto_continue=3)
        job, = s['jobs']
        self.assertEqual([c['id'] for c in job['scenarios']], ['interruption'])
        r = program(progress(s), report=True)
        self.assertEqual(r['scenarioCoverage']['results'][1:], before[1:])
        self.assertEqual(r['scenarioCoverage']['counts'], {'PASS': 4})
        self.assertFalse(r['continuation']['commands'])
        self.assertEqual(r['continuation']['passes'], 1)
        reply = respond(job)
        reply['results'] = [dict(case='interruption', source='job:3', nextCheck='Reworded question')]
        end = progress(program(s, [reply]))
        self.assertEqual(program(end, report=True)['continuation']['stopReason'], 'noProgress')

    def test_invalid_and_incompatible(self):
        for n in (0, True, -1, '2'):
            with self.assertRaises(ValueError):
                self.start(auto_continue=n)
        with self.assertRaises(ValueError):
            program(plan(), mode='full', auto_continue=2)
        for kw in (dict(report=True), dict(revisit=True), dict(conflicts=True)):
            with self.assertRaises(ValueError):
                program(drain(self.start()), auto_continue=2, **kw)

    def test_new_finding_still_needs_an_independent_verdict(self):
        import audit_view
        import backlog
        from test_clarification import verify
        from test_contract_path import action
        from test_program import answer
        project = dict(id='synthetic')
        saved = drain(self.start(project=project))
        s = program(saved, auto_continue=2)
        job, = s['jobs']
        reply = answer(job)
        reply['subjects'][0]['checks'] = [action()]
        waiting = program(s, [reply])
        review, = waiting['jobs']
        self.assertEqual(review['role'], 'verify')
        self.assertTrue(review['claims'][0]['challenge'])
        report = program(waiting, report=True)
        self.assertTrue(report['missingVerdicts'])
        self.assertFalse(backlog.build(report, project)['items'])
        with self.assertRaises(ValueError):
            program(waiting, [answer(review)])
        end = drain(program(waiting, [verify(review, 'disputed')]))
        report = program(end, report=True)
        self.assertFalse(any(item['readyForHandoff'] for item in backlog.build(report, project)['items']))
        self.assertIn('Дополнительные проходы', audit_view.render(report))

    def test_saturated_tail_cannot_skip_verification(self):
        from test_contract_path import action
        from test_program import answer
        used = len(drain(self.start())['history'])
        stopped = drain(self.start(limit=used + 1))
        issued = program(stopped, auto_continue=2)
        job, = issued['jobs']
        reply = answer(job)
        reply['subjects'][0]['checks'] = [action()]
        end = program(issued, [reply])
        report = program(end, report=True)
        self.assertEqual(end['remaining'], 0)
        self.assertEqual(report['continuation']['stopReason'], 'budgetExhausted')
        self.assertTrue(report['missingVerdicts'])
        self.assertEqual(report['completion'], 'INCOMPLETE')
        again = program(end, extend=1)
        self.assertEqual(again['jobs'][0]['role'], 'verify')

    def test_cli_checkpoint_uses_the_same_context(self):
        import json
        import sys
        import praxislint
        saved = drain(self.start())
        path = self.root / 'map.json'
        path.write_text(json.dumps(self.plan), encoding='utf8')
        cmd = [sys.executable, '-I', praxislint.ROOT / 'runner.py', 'program',
               '--expect-map', path, '--auto-continue', '2', '--revision']
        encoded = json.dumps(saved).encode()
        result = json.loads(subprocess.check_output(cmd + [self.rev], input=encoded))
        self.assertEqual(result['history'], saved['history'])
        self.assertEqual(result['jobs'][0]['intent'], 'follow-up')
        for args in (['0' * 40], [self.rev, '--auto-continue', '4'], [self.rev, '--export']):
            self.assertNotEqual(subprocess.run(cmd + args, input=encoded, capture_output=True).returncode, 0)
        path.write_text(json.dumps(dict(self.plan, budget=1)), encoding='utf8')
        self.assertNotEqual(subprocess.run(cmd + [self.rev], input=encoded, capture_output=True).returncode, 0)
