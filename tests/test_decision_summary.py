"""Evidence counts, delivery units and unresolved checks in the reading views."""
from copy import deepcopy
import unittest

import audit_view
import backlog
import brief
import roadmap
from program import program
from test_backlog import decision
from test_clarification import custom, verify
from test_contract_path import submit
from test_decision_trace import decoder
from test_late_causes import PROJECT as READER
from test_handoff import confirmed
from test_next_review import finding, first_wave, issued
from test_program import answer
from test_review_status import linked
from test_waves import plan


PROJECT = dict(id='typesetter', asOf='2027-02-01')
FORMATS = ('svg', 'pdf', 'png', 'eps', 'webp')


def layout_report(formats=FORMATS):
    # One shared width guard and two independent options at the same call site.
    checks = [custom(id='project/' + name, source='layout.py:8',
                     basis=dict(promise='Preserve the width of '+name, at='formats.md:2'),
                     cause='One scale ignores width', consequence='Clipped '+name,
                     fix='Honor width in the shared scaler', acceptance='Retain width for '+name)
              for name in formats]
    for name in ('font', 'margin'):
        checks.append(custom(id='project/'+name, source='layout.py:8',
                             basis=dict(promise='Keep '+name, at='formats.md:3'),
                             cause='Default '+name, consequence='Lost '+name,
                             fix='Forward '+name, acceptance='Keep explicit '+name))
    state = submit(program(plan(1), width=8, project=PROJECT, limit=5), checks)
    while state['jobs']:
        replies = []
        for job in state['jobs']:
            reply = verify(job) if job['role']=='verify' else answer(job)
            for row, claim in zip(reply.get('verdicts', []),job.get('claims', [])):
                if not claim.get('challenge'):
                    continue
                row.update(source='layout.py:8', counterexample='Default size retained')
                if claim['id'].split('/')[-1] in formats:
                    row['rootCause'] = dict(boundary='layout', mechanism='shared scaler')
                else:
                    row.pop('rootCause', None)
            replies.append(reply)
        state = program(state, replies)
    return program(state, report=True)


def products():
    report = layout_report()
    board = backlog.build(report, PROJECT)
    group, = board['handoffReviews']
    merge = confirmed(group)
    merge.update(reason='All five formats share the scaler')
    merge['confirmation'].update(source='layout.py:8', counterexample='Font and margin are independent')
    return report, board, dict(PROJECT, merges=[merge])

def mixed():
    state = program(plan(1), width=8, mode='exhaustive', critical=['E1'])
    state = program(state, [answer(j) for j in state['jobs']])
    replies = []
    for job in state['jobs']:
        reply = answer(job)
        if job['intent']=='independent':
            reply['subjects'][0]['checks'][0].update(status='PARTIAL', nextCheck='Check failure', source='more:8')
        replies.append(reply)
    state = program(state,replies)
    return program(program(state,[answer(j) for j in state['jobs']]),report=True)


class DecisionSummary(unittest.TestCase):
    def test_five_manifestations_and_two_adjacent_repairs(self):
        report, raw, config = products()
        original = deepcopy(report)
        self.assertEqual(len(raw['items']), 7)
        self.assertEqual(sum(i['readyForHandoff'] for i in raw['items']), 2)
        self.assertNotIn('accepted', [i['lane'] for i in raw['items']])
        board = backlog.build(report, config, raw)
        shared, = [i for i in board['items'] if len(i['evidence'])>1]
        self.assertEqual({(r['backlogKey'],r['acceptance']) for r in shared['evidence']},
                         {(i['key'],i['evidence'][0]['acceptance']) for i in raw['items'] if not i['readyForHandoff']})
        self.assertEqual(len({r['acceptance'] for r in shared['evidence']}), 5)
        job = roadmap.assignment(board)
        self.assertEqual([c['purpose'] for c in job['choices']], ['propose']*3)
        steps = [dict(key=c['key'], timing='next' if i else 'first', source=c['findings'][0]['source'],
                      reason=c['findings'][0]['consequence'], action=c['findings'][0]['fix'])
                 for i,c in enumerate(job['choices'])]
        result = roadmap.apply(board, dict(token=job['token'], steps=steps))
        self.assertEqual(sum(s['key']==shared['key'] for s in result['steps']), 1)
        with self.assertRaises(ValueError):
            roadmap.apply(board, dict(token=roadmap.assignment(raw)['token'], steps=steps))
        for attr in ('token','members'):
            bad = deepcopy(config)
            merge, = bad['merges']
            if attr=='token':
                merge['confirmation']['token'] = '0'*64
            else:
                merge['from'].pop()
            with self.assertRaises(ValueError):
                backlog.build(report,bad,raw)
        accepted = dict(config,decisions=[decision(shared,status='accepted')])
        plan = roadmap.assignment(backlog.build(report,accepted,raw))
        choices = {c['key']: c['purpose'] for c in plan['choices']}
        self.assertEqual(choices.pop(shared['key']), 'accepted')
        self.assertEqual(list(choices.values()), ['propose']*2)
        notes = linked(report,config)
        self.assertEqual(notes['backlog'],backlog.build(report,config))
        self.assertEqual(len([c for c in notes['causes'] if c['backlogKey']==shared['key']]), 5)
        for lang, markers in [('en',('Observations','Keys cleared for handoff','Blocked keys','Standalone proposals')),
                              ('ru',('Наблюдения','Ключи с техническим допуском','Удержанные ключи','Отдельные предложения'))]:
            notes['lang'] = lang
            for view in (brief.html(notes),brief.markdown(notes)):
                top = view.split('## ',2)[1] if view.startswith('#') else view.split('</section>')[0]
                for marker,n in zip(markers,(7,3,0,0)):
                    self.assertIn(marker+' '+str(n),top)
                self.assertIn(shared['key'],top)
        self.assertEqual(report,original)

    def assert_approvals(self, report, config, previous, counts, hidden=None):
        notes = dict(format=brief.NOTES, revision=report['revision'], scope='layout', limits='sample',
                     tldr='Check sizing.', first='Compare samples.', keep=[], risks=[], gaps=[],
                     areas={'DEV':'Options'}, tasks=[], roadmap=dict(next=[], later=[]))
        for lang, labels in [
                ('ru', ('Ключи с техническим допуском', 'Действующее согласие владельца',
                        'Приняты владельцем и допущены', 'Прежнее согласие на пересмотре')),
                ('en', ('Keys cleared for handoff', 'Current owner approvals',
                        'Accepted by owner and cleared', 'Prior approvals under review'))]:
            data = brief.build(dict(notes, lang=lang), report, config, previous)
            original = deepcopy(data)
            for render in (brief.markdown, brief.html):
                page = render(data)
                if render == brief.markdown:
                    top = page.split('## ', 2)[1]
                    proposals = page.split('## ' + ('Предложения' if lang == 'ru' else 'Proposals') + '\n')[1].split('## ')[0]
                else:
                    top = page.split('</section>')[0]
                    proposals = page.split('<section id="tasks">')[1].split('</section>')[0]
                if hidden:
                    self.assertNotIn(hidden, top)
                for label, count in zip(labels, counts):
                    self.assertIn(f'{label} {count}', top)
                    detail = f'**{label}** · {count}' if render == brief.markdown else f'{label} {count}'
                    self.assertIn(detail, proposals)
                self.assertEqual(data, original)
        return data['backlog']

    def test_hidden_owner_decision_changes_when_due(self):
        report = layout_report(FORMATS[:1])
        board = backlog.build(report, PROJECT)
        first, second, last = board['items']
        for date, current in [('2027-01-31', 0), ('2027-03-01', 1)]:
            with self.subTest(date=date):
                decisions = [decision(i, review='2027-01-29') for i in (first, second)]
                decisions.append(decision(last, status='accepted', review=date))
                result = self.assert_approvals(report, dict(PROJECT, decisions=decisions), board,
                                               (3, current, current, 1-current), last['key'])
                self.assertEqual(result['items'][2]['key'], last['key'])
                self.assertEqual(roadmap.purpose(result['items'][2]), 'accepted' if current else 'reconsider')

    def test_held_approval_and_expanded_scope(self):
        report, raw, group = products()
        original = next(i for i in raw['items'] if i['key'] == group['merges'][0]['into'])
        owner = decision(original, status='accepted')
        held = self.assert_approvals(report, dict(PROJECT, decisions=[owner]), raw, (2, 1, 0, 0))
        approved, = [i for i in held['items'] if i['lane'] == 'accepted']
        self.assertEqual(roadmap.purpose(approved), 'verify')
        expanded = self.assert_approvals(report, dict(group, decisions=[owner]), held, (3, 0, 0, 1))
        changed, = [i for i in expanded['items'] if i['key'] == original['key']]
        self.assertEqual((changed['decisionContent'], roadmap.purpose(changed)), ('unmatched', 'reconsider'))

    def test_question_and_action_precede_review_details(self):
        notes, report = decoder()
        data = brief.build(notes,report,READER)
        for page in (brief.html(data),brief.markdown(data)):
            self.assertLess(page.index('io/chunk.py:8'),page.index('review.md:1'))
            self.assertLess(page.index('Link check'),page.index('review.md:1'))
            self.assertIn('io/chunk.py:9',page)
            self.assertIn('Blocked keys 1',page)

    def test_selected_proposal_can_be_in_a_later_batch(self):
        state = first_wave(12)
        while state['phase']=='search':
            state = program(state, [finding(j) for j in state['jobs']])
        report = program(state,report=True)
        queue = deepcopy(report['nextReview'])
        selected = queue['priorityChecks'][-1]
        self.assertNotEqual(selected['assignment'],queue['priorityChecks'][0]['assignment'])
        data = linked(report,READER)
        notes = dict(format=brief.NOTES, lang='en', revision=report['revision'], scope='read',
                     limits='static', tldr='Check the selected input', keep=[], risks=[],
                     first='Read the contract', areas={'DEV':'read errors'}, gaps=[],
                     tasks=[dict(key='T1', ref=report['causeIndex'][selected['key']]['ref'],
                                 at='client:4', reason='error', counterexample='valid input')],
                     roadmap=dict(next=[], later=[]))
        for example in (data,brief.build(notes, report, READER)):
            for view in (brief.markdown(example),brief.html(example)):
                summary = view.split('--assignment ',1)
                self.assertEqual(len(summary),2)
                if example is data:
                    self.assertNotIn('T1 →',summary[0])
                    self.assertTrue(summary[1].startswith(str(queue['outstanding'][0])+' '))
                else:
                    self.assertIn('T1 → '+selected['key'],summary[0])
                    self.assertTrue(summary[1].startswith(str(selected['assignment'])+' '))
        self.assertEqual(report['nextReview'],queue)

    def test_no_permission_is_not_a_review(self):
        state = issued()
        job, = state['jobs']
        self.assertTrue({'cause','source','fix','acceptance'} <= job['claims'][0].keys())
        state = program(state,[dict(token=job['token'],unavailable='No permission to share')])
        report = program(state,report=True)
        self.assertEqual(len(report['missingVerdicts']),1)
        self.assertFalse(backlog.build(report,READER)['items'])
        view = audit_view.render(report)
        self.assertIn('Недоступные задания',view)
        self.assertIn('Утверждения без вердикта',view)
        self.assertNotIn('--retry-unavailable',view)

    def test_partial_observation_does_not_add_a_required_gap(self):
        report = mixed()
        cell, = [o['checks']['DEV-001'] for o in report['expected']['objects'] if 'DEV-001' in o['checks']]
        self.assertEqual([r['status'] for r in report['checks']],['PASS','PARTIAL'])
        self.assertNotIn('DEV-001',[g['id'] for g in report['gaps']])
        self.assertEqual(cell['status'],'PARTIAL')
        data = linked(report,None)
        for view in (audit_view.render(report),brief.markdown(data),brief.html(data)):
            for term in ('Пары MUST/SHOULD без PASS или FAIL','Ячейки с итогом UNKNOWN или PARTIAL',
                         'Наблюдения UNKNOWN или PARTIAL','Check failure',*cell['refs']):
                self.assertIn(term,view)
