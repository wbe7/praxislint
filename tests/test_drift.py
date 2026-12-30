"""Compare commitments across local exports, without inferring task closure."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from audit import audit
import bundle
from discovery import fingerprint
import drift
from program import program
from test_audit import practice, sample
from test_program import answer
from test_waves import plan


PROJECT = {'id': 'demo-worker'}


def check(status='PASS', **changes):
    row = dict(key='F1.1', target='service', scope='system', id='ARC-001', status=status,
               level='na' if status == 'N/A' else 'should', paths=[], source='guide.md:7')
    return dict(row, **changes)


def export(revision, *checks, **changes):
    return dict(dict(revision=revision, digest='catalog', checks=list(checks)), **changes)


def compare(previous, *checks, **changes):
    return drift.build(export('new', *checks, **changes), PROJECT, previous)


class Drift(unittest.TestCase):
    def test_transitions(self):
        cases = [
            ('PASS', 'PASS', 'preserved'), ('PASS', 'FAIL', 'regression'),
            ('PASS', 'UNKNOWN', 'unknown'), ('PASS', 'PARTIAL', 'partial'),
            ('PASS', None, 'not_checked'), ('PASS', 'N/A', 'no_longer_applicable'),
            ('FAIL', 'PASS', 'now_passing'), ('FAIL', None, 'not_checked'),
            ('FAIL', 'FAIL', 'still_failing'), ('N/A', 'PASS', 'now_applicable'),
            ('N/A', 'FAIL', 'now_applicable'), ('N/A', 'N/A', 'still_excluded')]
        for before, after, transition in cases:
            with self.subTest(before=before, after=after):
                old = export('old', check(before))
                result = compare(old, *([check(after)] if after else []))
                self.assertEqual(result['counts'], {transition: 1})
                row, = result['items']
                self.assertEqual(row['before']['status'], before)
                self.assertEqual(row['current']['status'], after or 'NOT_CHECKED')
                self.assertEqual(row['transition'], transition)

    def test_no_credit_for_missing_or_disputed_evidence(self):
        for claim in [check('FAIL', source=' '), check('FAIL', decision='pending'),
                      check('FAIL', challenge=True), check('FAIL', decision='disputed'),
                      check('FAIL', level='unknown'), check('FAIL', source=None)]:
            result = compare(export('old', check()), claim)
            self.assertEqual(result['items'][0]['current']['status'], 'UNKNOWN')
            self.assertEqual(result['items'][0]['before']['status'], 'PASS')
        self.assertEqual(compare(export('old', check('FAIL')), check(source=''))['counts'],
                         {'source_missing': 1})

    def test_last_decision_survives_gaps_without_becoming_a_fresh_pass(self):
        before = drift.build(export('one', check()), PROJECT)
        for rev, checks in [('two', []), ('three', [check('UNKNOWN')]), ('four', [])]:
            before = drift.build(export(rev, *checks), PROJECT, before)
            self.assertEqual(before['items'][0]['before']['revision'], 'one')
        result = compare(before, check('FAIL'))
        self.assertEqual(result['counts'], {'regression': 1})
        self.assertEqual(result['items'][0]['before']['evidence'][0]['source'], 'guide.md:7')
        self.assertEqual(result['previousRevision'], 'four')
        conflict = compare(result, check())
        self.assertEqual(conflict['counts'], {'same_revision_conflict': 1})
        fresh = drift.build(export('later', check('FAIL')), PROJECT, conflict)
        self.assertEqual(fresh['counts'], {'first_decision': 1})

    def test_lost_scenario_reference_affects_only_its_checks(self):
        old = export('old', check(), check(key='F1.2', target='other'))
        indexed = dict(results=[dict(refs=['F1.1'], sourceIssues=['invalid line'])])
        result = compare(old, check('FAIL'), check(key='F1.2', target='other'),
                         scenarioCoverage=indexed)
        self.assertEqual(result['counts'], {'source_missing': 1, 'preserved': 1})

    def test_bound_literals_are_exact_across_reports_and_gaps(self):
        group = dict(operation='collect', stage='decode', condition='band', promise='warn',
                     source='spec:3', checks=['F1.1'])
        first = export('a', check(guarantee=group))
        saved = drift.build(first, PROJECT)
        for field in ('operation', 'stage', 'condition', 'promise'):
            for left, right in [('North', 'north'), ('x  y', 'x y'), ('a\tb', 'a b'),
                                ('item ', 'item'), ('ß', 'ss')]:
                with self.subTest(field=field, left=left, right=right):
                    old = export('a', check(guarantee=dict(group, **{field:left})))
                    changed = check('FAIL', guarantee=dict(group, **{field:right}))
                    reverse = compare(export('a', changed), old['checks'][0])
                    self.assertEqual(reverse['counts'], {'new':1, 'not_checked':1})
                    for prior in (old, drift.build(old, PROJECT)):
                        split = compare(prior, changed)
                        self.assertEqual(split['counts'], {'new':1, 'not_checked':1})
                        later = drift.build(export('c', dict(old['checks'][0], status='FAIL')),
                                            PROJECT, split)
                        self.assertEqual(later['counts'], {'regression':1, 'not_checked':1})
        moved = dict(group, checks=['K2'], source='spec:11')
        failed = check('FAIL', key='K2', guarantee=moved)
        lost = compare(saved, dict(failed, source=''))
        self.assertEqual(lost['counts'], {'source_missing':1})
        self.assertEqual(compare(saved, dict(failed, guarantee=dict(moved, source=' ')))['counts'],
                         {'source_missing':1})
        gap = drift.build(export('gap'), PROJECT, lost)
        current = drift.build(export('c', failed), PROJECT, gap)
        self.assertEqual(current['counts'], {'regression':1})
        self.assertEqual(current['items'][0]['before']['revision'], 'a')
        fixed = drift.build(export('d', check(guarantee=group)), PROJECT, current)
        self.assertEqual(fixed['counts'], {'now_passing':1})
        for invalid in (None, '', '  ', 42):
            with self.assertRaises(ValueError):
                compare(saved, check(guarantee=dict(group, stage=invalid)))

    def test_old_folded_guarantees_need_original_reports_even_for_lowercase(self):
        # Freeze the former key and subject independently of the current writer.
        group = dict(operation='collect', stage='decode', condition='north', promise='warn',
                     source='spec:3', checks=['F1.1'])
        report = export('a', check(guarantee=group))
        current = drift.build(report, PROJECT)
        changed = deepcopy(current)
        changed['items'][0]['current']['subject']['guarantee'][2] = 'North'
        changed['seal'] = fingerprint({k:v for k,v in changed.items() if k!='seal'})
        with self.assertRaisesRegex(ValueError, 'subject mismatch'):
            compare(changed, check(guarantee=group))
        legacy = deepcopy(current)
        item, = legacy['items']
        subject = item['current']['subject']
        subject['guarantee'] = ['collect', 'decode', 'north', 'warn']
        item['key'] = 'D-' + fingerprint([PROJECT['id'], subject])[:24]
        legacy['seal'] = fingerprint({k:v for k,v in legacy.items() if k!='seal'})
        unchanged = deepcopy(legacy)
        for status in ('PASS','FAIL'):
            with self.assertRaisesRegex(ValueError, 'original'):
                compare(legacy, check(status, guarantee=group))
        self.assertEqual(legacy, unchanged)
        self.assertEqual(compare(report, check(guarantee=group))['counts'], {'preserved':1})
        legacy['items'][0]['transition'] = 'preserved'
        with self.assertRaisesRegex(ValueError, 'snapshot changed'):
            compare(legacy, check(guarantee=group))

    def test_local_promise_requires_same_contract(self):
        basis = {'promise': 'Publish one copy', 'at': 'terms.md:3'}
        row = check(scope='operation', id='project/unique', level='project', basis=basis)
        old = export('old', row)
        self.assertEqual(compare(old, dict(row, status='FAIL'))['counts'], {'regression': 1})
        changed = dict(row, status='FAIL', basis=dict(basis, promise='Publish two copies'))
        self.assertEqual(compare(old, changed)['counts'], {'policy_changed': 1})

    def test_policy_applicability_and_identity(self):
        old = export('old', check())
        self.assertEqual(compare(old, check('FAIL'), digest='next')['counts'], {'policy_changed': 1})
        self.assertEqual(compare(old, check('FAIL', level='must'))['counts'], {'policy_changed': 1})
        promise = dict(id='ARC-001', promise='List parties', source='agreement:5')
        self.assertEqual(compare(old, check('FAIL', obligation=promise))['counts'], {'policy_changed': 1})
        for claim in [check('FAIL', target='other'), check('FAIL', scope='component')]:
            self.assertEqual(compare(old, claim)['counts'], {'not_checked': 1, 'new': 1})

    def test_path_identity_survives_renumbering_and_grouping(self):
        def trace(keys, component='client', **options):
            entries = [dict(key=k, path=k, label=name, component=component,
                            operation='read', source='web.py:'+k[1:]) for k,name in keys]
            return check(scope='operation', paths=[k for k,_ in keys],
                         profile=dict(entries=entries), **options)
        old = export('old', trace([('E1','GET /a'), ('E2','GET /b')]))
        row = trace([('E9','GET /a')], status='FAIL')
        self.assertEqual(compare(old, row)['counts'], {'regression': 1, 'not_checked': 1})
        for alternative in [trace([('E5','GET /a')], component='other'),
                            trace([('E5','GET /a')], aspect='retry')]:
            self.assertEqual(compare(old, alternative)['counts'], {'new': 1, 'not_checked': 2})
        legacy = deepcopy(row)
        del legacy['profile']['entries'][0]['component']
        self.assertEqual(compare(export('old', legacy), legacy)['counts'], {'identity_unknown': 1})

    def test_conflicting_reviews_leave_question(self):
        old = export('old', check())
        result = compare(old, check('FAIL'), check(key='F3.1'))
        self.assertEqual(result['counts'], {'conflict': 1})
        self.assertEqual(len(result['items'][0]['current']['evidence']), 2)
        self.assertEqual(compare(old, check(), check(key='F3.1'))['counts'], {'preserved': 1})

    def test_wrong_project_format_or_damaged_history(self):
        before = drift.build(export('one', check()), PROJECT)
        damaged = deepcopy(before)
        damaged['items'][0]['current']['subject']['target'] = 'other'
        del damaged['seal']
        damaged['seal'] = fingerprint(damaged)
        before['items'].clear()
        for invalid in [before, export('old', projectId='other'), export('old', format='unknown'),
                        export('old', check('OK')), export('old', check(), check()),
                        export('old', check(paths=['E1'])), damaged, export('old', check(id=None)), {}, []]:
            with self.assertRaises(ValueError):
                compare(invalid, check())

    def test_real_exports_without_task(self):
        state = audit(plan(), limit=1)
        saved = audit(state, [practice(state['jobs'][0], sample())])
        report = audit(saved, export=True)
        snapshot = drift.build(report, PROJECT)
        self.assertEqual(snapshot['items'][0]['current']['status'], 'PASS')
        current = program(program(plan(), mode='quick', project=PROJECT), report=True)
        self.assertEqual(drift.build(current, PROJECT, snapshot)['counts'], {'not_checked': 1})

    def test_program_shared_pass_stays_with_its_component(self):
        def report(component):
            data = plan(2)
            data['audit']['operations'][0]['component'] = component
            state = program(data, mode='deep', width=8)
            saved = program(state, list(map(answer, state['jobs'])))
            return program(saved, report=True)
        result = drift.build(report('other'), PROJECT, report('original'))
        self.assertEqual(result['counts'], {'preserved': 1, 'not_checked': 1, 'new': 1})

    def test_user_example(self):
        root = Path(__file__).resolve().parents[1]
        examples = root / 'examples'
        result = subprocess.check_output(
            [sys.executable, '-B', root/'praxislint.py', 'drift', '--project', examples/'project.json',
             '--previous', examples/'drift-before.json'], input=(examples/'drift-after.json').read_bytes())
        self.assertEqual(json.loads(result)['counts'], {'regression': 1, 'not_checked': 1})
        with TemporaryDirectory() as work:
            package = Path(work) / 'kit.zip'
            bundle.build(package)
            with ZipFile(package) as z:
                z.extractall(work)
            runner = Path(work) / bundle.REVIEW / 'scripts/runner.py'
            cmd = [sys.executable, '-I', '-B', runner, 'drift', '--project', examples/'project.json']
            previous = Path(work) / 'previous.json'
            previous.write_bytes(subprocess.check_output(
                cmd, cwd=work, input=(examples/'drift-before.json').read_bytes()))
            chained = subprocess.check_output(
                [*cmd, '--previous', previous], cwd=work, input=(examples/'drift-after.json').read_bytes())
            self.assertEqual(chained, result)
