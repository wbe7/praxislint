"""Small, independently frozen samples. No checkout or worktree reads during comparison."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import drift
import test_evidence
from test_drift import PROJECT, check, export


class LocalDrift(unittest.TestCase):
    setUp = test_evidence.Evidence.setUp
    git = test_evidence.Evidence.git
    commit = test_evidence.Evidence.commit

    def compare(self, report, previous=None, error=None):
        kit = Path(__file__).resolve().parents[1]
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        project = Path(temp.name) / 'project.json'
        project.write_text(json.dumps(PROJECT))
        args = [sys.executable, '-EsB', kit/'praxislint.py', 'drift', '--project', project,
                '--repo', self.repo]
        if previous:
            path = Path(temp.name) / 'previous.json'
            frozen = json.dumps(previous).encode()
            path.write_bytes(frozen)
            args.extend(['--previous', path])
        run = subprocess.run(args, input=json.dumps(report).encode(), capture_output=True)
        if previous:
            self.assertEqual(path.read_bytes(), frozen)
        if error:
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(error, run.stderr.decode())
            self.assertFalse(run.stdout)
        else:
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(run.stdout)
            self.assertEqual(result, drift.build(report, PROJECT, previous))
            return result

    def test_same_totals_distinct_conditions_and_three_revisions(self):
        def sample(revision, statuses):
            return export(revision, *(check(s, key='K'+str(i), aspect=name)
                          for i, (name, s) in enumerate(statuses)), projectId=PROJECT['id'])
        a = self.commit({'map': 'A B'})
        first = sample(a, [('external', 'PASS'), ('internal', 'FAIL')])
        baseline = self.compare(first)
        b = self.commit({'map': 'A C', 'unrelated': 'paint'})
        second = sample(b, [('internal', 'PASS'), ('external', 'FAIL')])
        c = self.commit({'map': 'A B'})
        third = sample(c, [('external', 'FAIL'), ('internal', 'FAIL')])
        middle = self.compare(second, baseline)
        self.assertEqual(middle, self.compare(second, first))
        for result, expected in [(middle, {'external':'regression', 'internal':'now_passing'}),
                                 (self.compare(third, middle), {'external':'still_failing', 'internal':'regression'})]:
            self.assertEqual({x['current']['subject']['aspect']:x['transition']
                              for x in result['items']}, expected)
        other = sample(c, [('replacement','FAIL')])
        self.assertEqual(self.compare(other, baseline)['counts'], {'not_checked':2, 'new':1})

    def test_documented_sample_is_reusable_without_inventing_an_outcome(self):
        guide = (Path(__file__).resolve().parents[1]/'docs/drift.md').read_text(encoding='utf8')
        original = json.loads(guide.split('```json\n', 1)[1].split('```')[0])
        original['revision'] = self.commit({'policy': 'signal failure'})
        baseline = self.compare(original)
        current = deepcopy(original)
        current['revision'] = self.commit({'notes': 'new'})
        row, = current['checks']
        for changes, expected in [({'key':'other'}, 'preserved'),
                                  ({'level':'na', 'status':'N/A'}, 'no_longer_applicable'),
                                  ({'source':''}, 'source_missing')]:
            sample = dict(current, checks=[dict(row, **changes)])
            self.assertEqual(self.compare(sample, baseline)['counts'], {expected:1})
        conflict = dict(current, checks=[row, dict(row, key='other', status='FAIL')])
        self.assertEqual(self.compare(conflict, baseline)['counts'], {'conflict':1})

    def test_wrong_order_project_and_carried_reference(self):
        def sample(revision):
            return export(revision, check(), projectId=PROJECT['id'])
        a = self.commit({'map':'A'})
        b = self.commit({'map':'B'})
        c = self.commit({'map':'C'})
        self.compare(sample(a), sample(b), 'ancestry')
        self.compare(sample(b), dict(sample(a), projectId=None), 'projectId')
        self.compare(dict(sample(b), projectId=None), sample(a), 'projectId')
        self.compare(dict(sample(b), projectId='other'), sample(a), 'Wrong project')
        self.compare(sample('HEAD'), sample(a), 'full commit')
        # A legacy chain processed backwards can carry C through a gap at A.
        gap = dict(sample(a), checks=[])
        reversed_chain = drift.build(gap, PROJECT, sample(c))
        self.compare(sample(b), reversed_chain, 'ancestry')
        unresolved = dict(sample(c), checks=[check('UNKNOWN')])
        self.compare(sample(b), drift.build(gap, PROJECT, unresolved), 'ancestry')
        valid = self.compare(dict(sample(b), checks=[]), sample(a))
        self.assertEqual(self.compare(sample(c), valid)['counts'], {'preserved':1})
        self.assertEqual(self.compare(sample(b), dict(sample(a), digest='older'))['counts'],
                         {'policy_changed':1})
