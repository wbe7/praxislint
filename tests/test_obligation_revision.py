"""Late commitments require a new finding and separate review of its full scope."""
from copy import deepcopy
import json
import unittest

import audit
import audit_view
import backlog
import brief
from program import program
import revise
import roadmap
from test_clarification import verify
from test_contract_path import action
from test_late_causes import PROJECT, PROMISE, pick, reviewed, waiting
from test_program import answer, plan


FINDING = dict(action(), priority='P1', aspect='length', source='decode.py:14',
               cause='invalid length ignored', consequence='short frame published',
               fix='reject short frame', acceptance='reject length 2 with one byte, accept length 1')


def declared(checks=(), paths=('E1',), prior='confirmed', **changes):
    state = reviewed(waiting(FINDING, paths), prior)
    state = program(state, retry=True)
    job, = state['jobs']
    reply = answer(job)
    reply['subjects'][0].update(dict(dict(obligations=[PROMISE], checks=list(checks)), **changes))
    return program(state, [reply])


def finish(state, decision='confirmed'):
    job, = state['jobs']
    return program(state, [verify(job, decision)])


def edit(state):
    old, new = program(state, report=True)['checks'][:2]
    return dict(key=old['key'], replacement=new['key'], editor='writer', token=state['seal'])


def project(state, review=None, change=None, export=True):
    return revise.run(state, state['plan']['audit']['revision'], state['plan'], PROJECT,
                      [change or edit(state)], [review] if review else [], export)


def confirmation(state):
    job, = project(state, export=False)['jobs']
    return dict(key=job['original']['key'], token=job['token'], reviewer='peer', independent=True,
                decision='confirmed', source='terms.md:8 and decode.py:14',
                coverage='All frame lengths on the same entry, including truncated payloads',
                counterexample='A complete one-byte frame remains valid')


def revisit(state, *keys):
    return program(state, obligation_keys=list(keys), expected_revision=state['plan']['audit']['revision'],
                   expected_map=state['plan'], project=PROJECT)


class ObligationRevision(unittest.TestCase):
    def test_focused_recovery_and_replay(self):
        initial = declared()
        old, = program(initial, report=True)['checks']
        key = old['key']
        self.assertFalse(backlog.build(program(initial, report=True), PROJECT)['items'])
        for keys in [(key, key), ('F999.9',), ()]:
            with self.assertRaises(ValueError):
                revisit(initial, *keys)
        active = revisit(initial, key)
        job, = active['jobs']
        self.assertEqual(job['focus'][0]['obligation'], PROMISE)
        self.assertNotIn(FINDING['fix'], json.dumps(job))
        reply = answer(job)
        reply['subjects'][0]['checks'] = [FINDING]
        self.assertTrue(audit.validate_reply(job, reply)['valid'])
        pending = program(active, [reply])
        with self.assertRaises(ValueError):
            project(pending)
        state = finish(pending)
        saved = deepcopy(state)
        before = program(state, report=True)
        self.assertIn('--revisit-obligation', audit_view.render(before))
        with self.assertRaisesRegex(ValueError, 'already exists'):
            revisit(state, key)
        first, second = before['checks']
        self.assertEqual(first, old)
        self.assertEqual(second['heldBy'], key)
        self.assertEqual(second['decision'], 'confirmed')
        self.assertEqual(project(state)['checks'][1]['heldBy'], key)
        job, = project(state, export=False)['jobs']
        self.assertEqual(job['role'], 'coverage')
        self.assertEqual(job['conditions']['facts'], {'fallible':True})
        self.assertNotIn('independentReview', job['original'])
        self.assertEqual(job['claim']['obligation'], PROMISE)
        proof = confirmation(state)
        report = project(state, proof)
        self.assertEqual(state, saved)
        self.assertEqual(program(state, report=True), before)
        self.assertEqual(project(json.loads(json.dumps(saved)), proof), report)
        row, = report['checks']
        self.assertEqual(row['key'], second['key'])
        self.assertEqual(row['status'], 'FAIL')
        self.assertEqual(row['amendment']['suspended'], first)
        self.assertEqual(row['amendment']['review'], proof)
        board = backlog.build(report, PROJECT)
        item, = board['items']
        self.assertTrue(item['readyForHandoff'])
        self.assertFalse(item['decision'])
        self.assertFalse(board['questions'])
        choice, = roadmap.assignment(board)['choices']
        self.assertEqual(choice['purpose'], 'propose')
        notes = pick(report, FINDING['source'])
        self.assertEqual(brief.build(notes, report, PROJECT)['causes'][0]['state'], 'ready')
        for view in [audit_view.render(report), backlog.markdown(board), backlog.html(board)]:
            self.assertIn(key, view)
            self.assertIn(proof['coverage'], view)
        report['amendments']['records'].clear()
        with self.assertRaises(ValueError):
            backlog.build(report, PROJECT)

    def test_same_text_is_not_authority(self):
        state = finish(declared([FINDING]))
        proof = confirmation(state)
        original = program(state, report=True)
        self.assertFalse(backlog.build(original, PROJECT)['items'])
        args = state, original['revision'], state['plan'], PROJECT
        self.assertEqual(revise.run(*args, export=True)['checks'], original['checks'])
        for decision in ['unknown', 'disputed']:
            result = project(state, dict(proof, decision=decision))
            self.assertFalse(backlog.build(result, PROJECT)['items'])
            self.assertEqual(result['checks'][1]['heldBy'], proof['key'])
        for change in (dict(reviewer='ＷriTer'), dict(independent=False), dict(coverage=' '),
                       dict(counterexample=''), dict(token=state['seal']), dict(key='F0.0')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                project(state, dict(proof, **change))
        for change in (dict(token='old'), dict(editor='other'), dict(replacement=proof['key'])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                project(state, proof, dict(edit(state), **change))
        for edits, reviews in [([edit(state)]*2, [proof]), ([edit(state)], [proof]*2), ([], [proof])]:
            with self.assertRaises(ValueError):
                revise.run(*args, edits, reviews, True)
        other = finish(declared([FINDING], obligations=[dict(PROMISE, source='terms.md:12')]))
        with self.assertRaises(ValueError):
            project(other, proof)
        with self.assertRaises(ValueError):
            revise.run(state, 'c'*40, state['plan'], PROJECT, [edit(state)], [proof], True)

    def test_different_evidence_scope_or_effect_cannot_retire_hold(self):
        for change in (dict(aspect='type'), dict(cause='header length ignored'),
                       dict(consequence='partial metadata published'), dict(fix='discard frame'),
                       dict(acceptance='check minimum only'), dict(source='decode.py:15')):
            state = finish(declared([dict(FINDING, **change)]))
            with self.subTest(change=change), self.assertRaises(ValueError):
                project(state)
        for changes in [dict(target='alias'),dict(paths=('E1','E2')),dict(source='different context'),
                        dict(facts={'fallible':True, 'queue':True})]:
            state = finish(declared([FINDING], **changes))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                project(state)
        partial = declared(paths=('E1','E2'))
        with self.assertRaisesRegex(ValueError, 'Partial'):
            revisit(partial, program(partial, report=True)['checks'][0]['key'])
        for state in [finish(declared([FINDING], prior='unknown')),
                      finish(declared([FINDING], prior='disputed')),
                      finish(declared([FINDING]), 'disputed')]:
            with self.assertRaises(ValueError):
                project(state)
            self.assertFalse(backlog.build(program(state, report=True), PROJECT)['items'])

    def test_other_objections_and_owner_scope_survive(self):
        from test_backlog import decision
        from test_clarification import custom
        other = custom(**dict(FINDING, id='project/truncated'))
        waiting_for_review = declared([FINDING, other])
        job, = waiting_for_review['jobs']
        reply = verify(job)
        reply['verdicts'][1] = verify(job, 'disputed')['verdicts'][1]
        blocked = program(waiting_for_review, [reply])
        result = project(blocked, confirmation(blocked))
        one, two = result['checks']
        self.assertEqual(one['heldBy'], two['key'])
        self.assertEqual(two['decision'], 'disputed')
        self.assertFalse(backlog.build(result, PROJECT)['items'])

        previous = backlog.build(program(reviewed(waiting(FINDING)), report=True), PROJECT)
        owner = decision(previous['items'][0], status='accepted')
        config = dict(PROJECT, decisions=[deepcopy(owner)])
        state = finish(declared([FINDING]))
        updated = backlog.build(project(state, confirmation(state)), config, previous)
        item, = updated['items']
        self.assertEqual(item['decision'], owner)
        self.assertEqual(item['lane'], 'review')
        self.assertEqual(roadmap.assignment(updated)['choices'][0]['purpose'], 'reconsider')

    def test_exhaustive_selection_is_bounded_without_prior_verdict(self):
        state = program(plan(2), mode='exhaustive', width=8, critical=['E1','E2'], project=PROJECT)
        while state['jobs']:
            replies = []
            for job in state['jobs']:
                reply = answer(job)
                if job['role'] == 'trace':
                    subject, = reply['subjects']
                    reply['subjects'] = [dict(subject, paths=[p], checks=[FINDING])
                                         if job['intent']=='trace' else
                                         dict(subject, paths=[p], obligations=[PROMISE], checks=[])
                                         for p in subject['paths']]
                replies.append(reply)
            state = program(state, replies)
        left, right = program(state, report=True)['checks']
        self.assertNotIn('independentReview', left)
        both = revisit(state, left['key'], right['key'])
        self.assertEqual([j['focus'][0]['paths'] for j in both['jobs']], [['E1'],['E2']])
        active = revisit(state, left['key'])
        job, = active['jobs']
        reply = answer(job)
        reply['subjects'][0]['checks'] = [FINDING]
        state = finish(program(active, [reply]))
        old, still_open, new = program(state, report=True)['checks']
        change = dict(edit(state), replacement=new['key'])
        job, = project(state, change=change, export=False)['jobs']
        proof = dict(key=old['key'], token=job['token'], reviewer='peer', independent=True,
                     decision='confirmed', source='terms.md:8', coverage='All lengths via E1',
                     counterexample='A full frame via E1 remains accepted')
        result = project(state, proof, change)
        self.assertEqual(result['checks'][0], still_open)
        self.assertEqual(result['checks'][1]['status'], 'FAIL')
        self.assertIn(right['key'], result['causeIndex'])
        self.assertNotIn(left['key'], result['causeIndex'])
        self.assertEqual(result['completion'], 'INCOMPLETE')
        self.assertTrue(result['expected']['open'])
