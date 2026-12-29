"""A read-only next step must match the exact checkpoint, even across retries."""
from copy import deepcopy
import unittest

import audit_view
import brief
from program import assignment, program
from test_clarification import verify
from test_continuation import blank, drain
from test_contract_path import action
from test_late_causes import pick, PROJECT
from test_program import answer
from test_projected_conflict import trace
from test_waves import plan


def first_wave(count=26):
    s = program(plan(count),mode='exhaustive',project=PROJECT,width=8,size=1)
    return program(s,[blank(j) for j in s['jobs']])


def finding(job, priority='P1'):
    reply = answer(job)
    reply['subjects'][0]['checks'] = [dict(action(),priority=priority)]
    return reply


def advance_to_review(state):
    while state['jobs'] and state['phase']=='search':
        state = program(state,[blank(j) for j in state['jobs']])
    return state


def issued():
    state = first_wave(2)
    return advance_to_review(program(state,[finding(state['jobs'][0])]))


def select(state,number):
    return assignment(state,number,state['plan'],state['plan']['audit']['revision'],PROJECT)


class NextReview(unittest.TestCase):
    def views(self,state):
        checkpoint = deepcopy(state)
        report = program(state,report=True)
        self.assertEqual(state,checkpoint)
        yield audit_view.render(report)
        for lang in ('ru','en'):
            notes = dict(pick(report),lang=lang)
            data = brief.build(notes,report,PROJECT)
            yield brief.html(data)
            yield brief.markdown(data)

    def test_long_search_interim_and_remaining_work(self):
        s = first_wave()
        s = program(s,[finding(s['jobs'][0])])
        snapshot = deepcopy(s)
        report = program(s,report=True)
        self.assertEqual(report['queued'],18)
        candidate, = report['nextReview']['priorityChecks']
        self.assertEqual(candidate['status'],'notIssued')
        for page in self.views(s):
            self.assertNotIn('--assignment ',page)
            self.assertNotIn('--retry-unavailable',page)
        self.assertEqual(snapshot,s)
        ready = advance_to_review(s)
        self.assertEqual(ready['phase'],'interim')
        job, = ready['jobs']
        self.assertEqual(job['claims'][0]['key'],candidate['key'])
        for page in self.views(ready):
            for marker in (candidate['key'],'DEV-001','client:4','--assignment '+str(job['number']),
                           '--revision','--expect-map','--project'):
                self.assertIn(marker,page)
        reply = verify(job)
        result = program(ready,[reply])
        self.assertEqual(result['phase'],'follow-up')
        self.assertTrue(result['jobs'])
        self.assertFalse(program(result,report=True)['missingVerdicts'])
        self.assertEqual(result,program(advance_to_review(snapshot),[reply]))
        with self.assertRaisesRegex(ValueError,'consumed'):
            program(result,[reply])

    def test_priority_batch_preserves_siblings_even_with_identical_text(self):
        s = first_wave(12)
        while s['phase']=='search':
            s = program(s,[finding(j,'P1' if j['number']==19 else 'P2') for j in s['jobs']])
        first, second = s['jobs']
        report = program(s,report=True)
        focus, = report['nextReview']['priorityChecks']
        self.assertEqual(focus['key'],'F19.1')
        self.assertEqual(select(s,focus['assignment']),first)
        self.assertEqual(len(first['claims']),10)
        partial = verify(first)
        partial['verdicts'] = partial['verdicts'][:1]
        with self.assertRaises(ValueError):
            program(s,[partial])
        left = program(s,[verify(first)])
        self.assertEqual(left['jobs'],[second])
        self.assertEqual(left['history'][:-1],s['history'])
        self.assertEqual(select(left,second['number']),second)
        self.assertEqual(program(left,[verify(second)]),program(s,[verify(first),verify(second)]))

    def test_two_urgent_claims_in_one_job_need_one_assignment(self):
        s = first_wave(2)
        s = program(s,[finding(job,'P0') for job in s['jobs']])
        report = program(s,report=True)
        self.assertEqual(len(report['nextReview']['priorityChecks']),2)
        page = audit_view.render(report)
        self.assertEqual(page.count('--assignment '),1)
        for claim in s['jobs'][0]['claims']:
            self.assertIn(claim['key'],page)

    def test_pause_not_retry_then_real_unavailability(self):
        ready = issued()
        j, = ready['jobs']
        paused = program(ready,pause=True)
        for page in self.views(paused):
            self.assertIn('--resume',page)
            self.assertNotIn('--assignment ',page)
            self.assertNotIn('--retry-unavailable',page)
        with self.assertRaises(ValueError):
            select(paused,j['number'])
        self.assertEqual(program(paused,resume=True),ready)
        unable = program(ready,[dict(token=j['token'],unavailable='reviewer offline')])
        for page in self.views(unable):
            self.assertNotIn('--retry-unavailable',page)
        end = drain(unable)
        for page in self.views(end):
            self.assertIn('--retry-unavailable',page)
            self.assertNotIn('--assignment ',page)
        again = program(end,retry=True)
        retry, = again['jobs']
        self.assertEqual(retry['retryOf'],j['number'])
        self.assertNotEqual(retry['token'],j['token'])
        self.assertEqual(retry['claims'],j['claims'])
        self.assertEqual(end['history'],again['history'])
        self.assertEqual(program(again,report=True)['nextReview']['priorityChecks'][0]['assignment'],
                         retry['number'])
        with self.assertRaises(ValueError):
            program(again,[verify(j)])
        self.assertFalse(program(program(again,[verify(retry)]),report=True)['missingVerdicts'])

    def test_only_explicit_peer_and_no_artificial_second_verdict(self):
        for report in trace(dict(priority='P1')):
            choice, = report['nextReview']['priorityChecks']
            self.assertEqual(choice['key'],report['checks'][1]['key'])
            self.assertEqual(choice['check'],report['checks'][0]['key'])
            self.assertEqual(choice['status'],'evidence')
            self.assertIsNone(choice['assignment'])
            self.assertNotIn('--assignment ',audit_view.render(report))
        for report in trace(dict(priority='P1',cause='other cause',source='other.py:14')):
            self.assertFalse(report['nextReview']['priorityChecks'])

    def test_critical_shortfall_and_no_repository_recovery(self):
        for mode in ('deep','full','exhaustive'):
            state = program(plan(1),mode=mode,width=8,critical=['E1'],limit=60)
            while state['jobs']:
                replies = [answer(j) if j['intent']=='trace' or j['role']=='verify' else blank(j)
                           for j in state['jobs']]
                state = program(state,replies)
            r = program(state,report=True)
            self.assertEqual(r['nextReview']['criticalPaths'],[dict(path='E1',completed=1,assignments=[])])
            self.assertEqual(r['nextReview']['status'],'stopped')
            self.assertEqual(r['completion'],'INCOMPLETE')
            self.assertEqual(r['continuation']['stopReason'],'noEligibleWork')
            self.assertFalse(r['continuation']['commands'])
            self.assertIn('E1 · 1/2',audit_view.render(r))
            self.assertNotIn('--revisit-depth',audit_view.render(r))
            self.assertEqual(program(state),state)

    def test_last_slot_without_recovery_is_not_an_extension_prompt(self):
        for mode in ('deep','full','exhaustive'):
            opts = dict(mode=mode,width=8,critical=['E1'])
            used = len(drain(program(plan(1),limit=60,**opts))['history'])
            end = drain(program(plan(1),limit=used,**opts))
            report = program(end,report=True)
            self.assertEqual(end['remaining'],0)
            self.assertEqual(report['continuation']['stopReason'],'noEligibleWork')
            self.assertNotIn('--extend',audit_view.render(report))
            self.assertFalse(program(end,extend=1)['jobs'])

    def test_limits_and_short_modes(self):
        for mode in ('quick','standard'):
            r = program(program(plan(1),mode=mode),report=True)
            self.assertNotIn('nextReview',r)
            self.assertNotIn('continuation',r)
        for budget in (None,0):
            m = plan(1)
            if budget is not None:
                m['budget'] = budget
            s = program(m,mode='exhaustive',limit=0)
            r = program(s,report=True)
            self.assertEqual(r['nextReview']['status'],'limited')
            self.assertEqual(r['continuation']['stopReason'],'budgetExhausted')
            self.assertEqual('--extend 1' in audit_view.render(r),budget is None)
            if budget is None:
                self.assertTrue(program(s,extend=1)['jobs'])
            else:
                with self.assertRaises(ValueError):
                    program(s,extend=1)
