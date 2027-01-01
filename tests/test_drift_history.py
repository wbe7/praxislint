"""A data gap must neither hide a contradiction nor invent one."""
from copy import deepcopy
from itertools import permutations
import json
import unittest

import backlog
from discovery import fingerprint
import drift
from test_backlog_p4 import check as acceptance, reviewed
from test_drift import PROJECT, check, export


def step(previous, revision, *rows, **options):
    result = drift.build(export(revision, *rows, **options), PROJECT, previous)
    return json.loads(json.dumps(result))


class DriftHistory(unittest.TestCase):
    def test_omissions_preserve_an_open_reference_without_deciding_it(self):
        missing = dict(results=[dict(refs=['F1.1'], sourceIssues=['invalid line'])])
        for status, reason in [('PASS', 'source_missing'), ('PARTIAL', 'partial'),
                               ('UNKNOWN', 'unknown'), ('NOT_CHECKED', 'not_checked')]:
            with self.subTest(reason=reason):
                first = export('a', check(status, nextCheck='verify scope'),
                               scenarioCoverage=missing if status == 'PASS' else {})
                direct = step(first, 'd', check('FAIL'))
                reference = direct['items'][0]['before']
                self.assertEqual(reference['reason'], reason)
                previous = first
                for revision in ('b', 'c', 'd'):
                    previous = step(previous, revision)
                    row, = previous['items']
                    self.assertEqual(row['transition'], 'not_checked')
                    self.assertEqual(row['current']['evidence'], [])
                    self.assertEqual(row['before'], reference)
                answer = step(previous, 'd', check('FAIL'))
                self.assertEqual(answer['counts'], {'first_decision': 1})
                self.assertEqual(answer['items'], direct['items'])
                changed = step(previous, 'd', check(), digest='other')
                self.assertEqual(changed['counts'], {'policy_changed': 1})

    def test_explicit_gap_supersedes_an_older_question(self):
        for status in ('UNKNOWN', 'NOT_CHECKED'):
            with self.subTest(status=status):
                earlier = export('a', check('PARTIAL', nextCheck='inspect timeout'))
                newer = step(earlier, 'b', check(status, nextCheck='verify retry'))
                skipped = step(newer, 'c')
                answer = step(skipped, 'd', check())
                self.assertEqual(answer['counts'], {'first_decision': 1})
                self.assertEqual(answer['items'][0]['before'], newer['items'][0]['current'])
                self.assertEqual(answer['items'][0]['before']['evidence'][0]['nextCheck'], 'verify retry')

    def test_refutation_among_gaps_and_matching_controls(self):
        for start, end, ordinary in [('PASS', 'FAIL', 'regression'), ('FAIL', 'PASS', 'now_passing'),
                                     ('N/A', 'PASS', 'now_applicable'), ('FAIL', 'N/A', 'no_longer_applicable')]:
            for gap in ('UNKNOWN', 'PARTIAL', 'NOT_CHECKED'):
                for same in (False, True):
                    for skips in (0, 2):
                        with self.subTest(start=start, end=end, gap=gap, same=same, skips=skips):
                            first = export('a', check(start))
                            for _ in range(skips):
                                first = step(first, 'a')
                            answer = check(start if same else end, source='review.md:1')
                            question = check(gap, key='F2.1', nextCheck='check the second client')
                            middle = step(first, 'a', answer, question)
                            expected = gap.lower() if same else 'same_revision_conflict'
                            self.assertEqual(middle['counts'], {expected: 1})
                            self.assertEqual(middle, step(first, 'a', question, answer))
                            for i in range(skips):
                                middle = step(middle, 'gap' + str(i))
                            final = step(middle, 'b', check(end))
                            self.assertEqual(final['counts'], {ordinary if same else 'first_decision': 1})
                            reference = final['items'][0]['before']
                            self.assertEqual(reference['revision'], 'a')
                            if not same:
                                self.assertEqual(reference['reason'], 'conflict')
                                self.assertEqual({p['status'] for p in reference['evidence']}, {start, end, gap})

    def test_mixed_report_first_and_repeated_assertions_do_not_settle_a_conflict(self):
        rows = [check('FAIL'), check('UNKNOWN', key='F2.1')]
        mixed = export('a', *rows)
        disputed = step(mixed, 'a', check())
        self.assertEqual(disputed['counts'], {'same_revision_conflict': 1})
        repeated = step(disputed, 'a', *rows)
        self.assertEqual(repeated, step(repeated, 'a', *rows))
        self.assertEqual(step(repeated, 'a', check())['counts'], {'same_revision_conflict': 1})
        fresh = step(repeated, 'b', check())
        self.assertEqual(fresh['counts'], {'first_decision': 1})
        self.assertEqual(step(fresh, 'c', check('FAIL'))['counts'], {'regression': 1})

    def test_only_the_same_subject_and_revision_lose_the_reference(self):
        first = export('a', check(), check(key='F2.1', target='worker'))
        for revision, expected in [('a', 'first_decision'), ('b', 'regression')]:
            middle = step(first, revision, check('FAIL'), check('PARTIAL', key='F3.1'))
            final = step(middle, 'c', check('FAIL'), check('FAIL', key='F2.1', target='worker'))
            outcomes = {i['current']['subject']['target']: i['transition'] for i in final['items']}
            self.assertEqual(outcomes, {'service': expected, 'worker': 'regression'})
        changed = step(export('a', check()), 'a', check('FAIL'), digest='new')
        self.assertEqual(changed['counts'], {'policy_changed': 1})

    def test_gap_reason_and_evidence_do_not_depend_on_report_order(self):
        rows = [check('PARTIAL'), check('UNKNOWN', key='F2.1'), check('NOT_CHECKED', key='F3.1'),
                check('UNKNOWN', key='F4.1', source=None)]
        for size in (2, 3, 4):
            original = step(None, 'a', *rows[:size])
            for order in permutations(rows[:size]):
                self.assertEqual(step(None, 'a', *order), original)

    def test_read_legacy_mixed_snapshot_without_rewriting_or_trusting_its_summary(self):
        # The previous writer kept the opposing row but recorded a plain gap.
        old = step(export('a', check()), 'a', check('FAIL'), check('UNKNOWN', key='F2.1'))
        old['items'][0]['transition'] = 'unknown'
        old['counts'] = {'unknown': 1}
        old.pop('seal')
        old['seal'] = fingerprint(old)
        saved = deepcopy(old)
        result = step(old, 'b', check('FAIL'))
        self.assertEqual(result['counts'], {'first_decision': 1})
        self.assertEqual(old, saved)
        old['items'][0]['current']['evidence'].clear()
        with self.assertRaisesRegex(ValueError, 'snapshot changed'):
            step(old, 'b', check('FAIL'))

    def test_a_pass_after_a_dispute_is_not_task_acceptance(self):
        finding = reviewed(level='must')
        scope = {k: finding[k] for k in ('id', 'target', 'scope', 'paths', 'profile', 'level')}
        passed = check(category='observation', **scope)
        gap = check('UNKNOWN', category='question', key='F3.1', nextCheck='inspect retry', **scope)
        first, middle, last = export('a', finding), export('a', passed, gap), export('b', passed)
        comparison = drift.build(last, PROJECT, drift.build(middle, PROJECT, first))
        self.assertEqual(comparison['counts'], {'first_decision': 1})
        board = backlog.build(first, PROJECT)
        issue, = board['items']
        pending = backlog.build(middle, PROJECT, board)
        self.assertFalse(backlog.build(last, PROJECT, pending)['comparison']['fixed'])
        proof = acceptance(issue, revision='b')
        verified = backlog.build(last, dict(PROJECT, rechecks=[proof]), pending)
        self.assertEqual(verified['comparison']['fixed'], [proof])

    def test_a_second_review_on_a_later_revision_cannot_erase_its_challenge(self):
        for start, end, expected in [('PASS', 'FAIL', 'regression'), ('FAIL', 'PASS', 'now_passing')]:
            mixed = [check(end), check('PARTIAL', key='F2.1')]
            conflict = [check(start), check(end, key='F2.1')]
            projected = [check('UNKNOWN', key=p['key'], decision='disputed', reportedStatus=p['status'],
                               relatedChecks=[other['key']]) for p, other in zip(conflict, reversed(conflict))]
            for rows in (mixed, conflict, projected):
                with self.subTest(start=start, rows=rows):
                    previous = step(export('a', check(start)), 'b', *rows)
                    for gap in ([], [check('UNKNOWN', key='F3.1')], []):
                        previous = step(previous, 'b', *gap)
                    challenged = step(previous, 'b', check(start))
                    self.assertEqual(challenged['counts'], {'conflict': 1})
                    item, = challenged['items']
                    self.assertEqual(item['before']['revision'], 'a')
                    self.assertEqual(item['current']['status'], 'UNKNOWN')
                    prior = [p for p in item['current']['evidence'] if 'priorReason' in p]
                    self.assertTrue(prior)
                    self.assertEqual(challenged, step(challenged, 'b', check(start)))
                    final = step(challenged, 'c', check(end))
                    self.assertEqual(final['counts'], {expected: 1})
                    self.assertEqual(final['items'][0]['before']['revision'], 'a')
                    self.assertEqual(len(final['items'][0]['current']['evidence']), 1)

    def test_a_mixed_first_observation_survives_an_omission_before_the_opposing_answer(self):
        first = export('a', check('FAIL'), check('UNKNOWN', key='F2.1'))
        missing = step(first, 'a')
        answer = step(missing, 'a', check('PASS'))
        self.assertEqual(answer['counts'], {'same_revision_conflict': 1})
        self.assertEqual(step(answer, 'b', check('FAIL'))['counts'], {'first_decision': 1})

    def test_consistent_later_evidence_can_become_a_reference(self):
        first = export('a', check())
        for status, expected in [('PASS', 'preserved'), ('FAIL', 'regression')]:
            earlier = step(first, 'b', check(status), check('UNKNOWN', key='F2.1'))
            skipped = step(earlier, 'b')
            accepted = step(skipped, 'b', check(status))
            self.assertEqual(accepted['counts'], {expected: 1})
            self.assertEqual(len(accepted['items'][0]['current']['evidence']), 1)
            self.assertEqual(step(accepted, 'c', check())['items'][0]['before']['revision'], 'b')

    def test_invalid_evidence_in_a_sealed_gap_requires_the_original_reports(self):
        for invalid in (None, {'status': 'other'}, {'status': 'UNKNOWN', 'priorReason': 'other'}):
            old = step(export('a', check()), 'a', check('UNKNOWN'))
            old['items'][0]['current']['evidence'] = [invalid]
            old.pop('seal')
            old['seal'] = fingerprint(old)
            with self.assertRaisesRegex(ValueError, 'Rebuild from the original reports'):
                step(old, 'b', check('FAIL'))
