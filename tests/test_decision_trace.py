"""An observation, its holds and its citations are three different facts."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import backlog
import brief
import roadmap
from program import program
from test_backlog import decision
from test_backlog_p4 import custom, reviewed as finding, run
from test_clarification import verify
from test_contract_path import action
from test_program import answer
from test_waves import plan
from test_handoff import open_check
from test_late_causes import pick, reviewed, waiting, PROJECT
from test_projected_conflict import trace


def decoder():
    state=program(plan(1),width=8,project=PROJECT,critical=['E1'])
    questions = iter([('decode','io/chunk.py:8 · rotation truncates a batch'),
                      ('scan','io/chunk.py:9 · reader also discards length')])
    while state['jobs']:
        replies=[]
        for job in state['jobs']:
            reply=answer(job)
            if job['intent']=='trace':
                reply['subjects'][0].update(target='decode',checks=[dict(action(),
                    priority='P1',source='lib/decoder.py:12-14',cause='length is discarded',
                    consequence='second record is skipped',fix='preserve record length',
                    acceptance='read both entries and still reject a truncated batch')])
            elif job['intent']=='independent':
                target,source=next(questions)
                reply['subjects'][0].update(target=target,checks=[dict(
                    id='DEV-001',status='UNKNOWN',source=source,nextCheck='Needs independent review')])
            elif job['role']=='trace':
                reply['subjects']=[]
            elif job['role']=='verify':
                reply=verify(job)
                for item in reply['verdicts']:
                    item.pop('rootCause',None)
                    item.update(source='review.md:1',counterexample='one record succeeds')
            replies.append(reply)
        state=program(state,replies)
    report=program(state,report=True)
    notes=pick(report,'lib/decoder.py:13')
    notes['tasks'][0].update(reason='lost records', counterexample='a single record is returned')
    return notes,report


class DecisionTrace(unittest.TestCase):
    def test_distinct_questions_same_suggestion(self):
        notes, report = decoder()
        original = deepcopy(report)
        for lang in ('ru','en'):
            data = brief.build(dict(notes, lang=lang),report,PROJECT)
            board = data['backlog']
            item, = board['items']
            case, = data['investigations']
            self.assertFalse(item['readyForHandoff'] or case['readyForHandoff'])
            groups = {g['kind']:g['ref'] for g in board['handoffReviews']}
            self.assertEqual(case['questionLinks'], [
                dict(question=0, key='F5.1', status='UNKNOWN', via=['check','mapped'],
                     reviewRefs=[groups['check'],groups['mapped']]),
                dict(question=1, key='F6.1', status='UNKNOWN', via=['mapped'],reviewRefs=[groups['mapped']])])
            self.assertEqual(case['firstQuestion'],0)
            self.assertEqual(roadmap.assignment(board)['choices'][0]['purpose'],'verify')
            self.assertEqual(case,board['investigations'][0])
            title = 'Расследовать до передачи' if lang=='ru' else 'Investigate before handoff'
            views = [brief.html(data).split('id="investigations"')[1].split('</section>')[0],
                     brief.markdown(data).split('## '+title)[1].split('\n## ')[0]]
            for view in views:
                for field in ['F5.1','F6.1','UNKNOWN','lib/decoder.py:12-14','length is discarded',
                              'second record is skipped','GET /1','@route.py','io/chunk.py:8','io/chunk.py:9','review.md:1',
                              'Один вход' if lang=='ru' else 'Same mapped input',
                              'Проверка риска' if lang=='ru' else 'Risk check',
                              'Проверка связи' if lang=='ru' else 'Link check']:
                    self.assertIn(field,view)
                self.assertEqual(view.count('rotation truncates a batch'),1)
            for render in (backlog.html, backlog.markdown, backlog.brief):
                view = render(board).split('Расследовать до передачи',1)[1]
                self.assertIn('Проверка связи',view)
                self.assertIn('Проверка риска',view)
                self.assertIn('F6.1',view)
        self.assertEqual(report,original)

    def test_no_new_link_from_an_unrelated_question_or_missing_metadata(self):
        row = finding(priority='P1')
        clear = run('x',None,row,open_check(target='other'))
        self.assertTrue(clear['items'][0]['readyForHandoff'])
        self.assertFalse(clear['investigations'])
        unknown = open_check(source='no recorded address', nextCheck='check later')
        board = run('x',None,row,unknown)
        case, = board['investigations']
        ref = board['handoffReviews'][0]['ref']
        self.assertEqual(case['questionLinks'],[dict(question=0,status='UNKNOWN',via=['check'],reviewRefs=[ref])])
        self.assertIn('no recorded address',backlog.markdown(board))
        other = finding(id='API-003',target='mirror',category='defect',fix='clear queue')
        board = run('x',None,row,other)
        self.assertTrue(all(not i.get('questionLinks') for i in board['investigations']))

    def test_owner_acceptance_and_member_specific_question(self):
        a,b=finding(key='F1.1'), custom(key='F2.1')
        base = run('v1',None,a)
        owner = decision(base['items'][0],status='accepted')
        held = run('v2',base,a,open_check(),decisions=[owner])
        item, = held['items']
        self.assertEqual(item['lane'],'accepted')
        self.assertFalse(item['readyForHandoff'])
        self.assertEqual(roadmap.assignment(held)['choices'][0]['purpose'],'verify')
        keys = {i['evidence'][0]['key']:i['key'] for i in run('v2',None,a,b)['items']}
        merged = dict(into=keys['F1.1'],reason='review together')
        merged['from'] = [keys['F2.1']]
        q = open_check(id=b['id'],target=b['target'],basis=b['basis'],key='F8.1')
        both = run('v2',None,a,b,q,merges=[merged])
        cases = {e['key']:e for e in both['investigations']}
        self.assertEqual(cases['F2.1']['questionLinks'][0]['key'],'F8.1')
        self.assertFalse(cases['F1.1']['questionLinks'])
        self.assertNotIn('R-',cases['F1.1']['nextCheck'])
        self.assertFalse(any(c['readyForHandoff'] for c in cases.values()))

    def test_projected_conflict_retains_both_sources_without_a_remedy(self):
        _, report = trace(dict(acceptance='unapproved remedy'))
        board = backlog.build(report,dict(id='conflict'))
        self.assertFalse(board['items'])
        page = backlog.html(board).split('id="investigations"')[1].split('</section>')[0]
        for field in ['F4.1','client:4','client.py:19','adapter already validates','disputed','UNKNOWN',
                      'F12.1','client:5','PASS']:
            self.assertIn(field,page)
        self.assertNotIn('unapproved remedy',page)

    def test_markup_and_duplicate_keys_never_supply_a_link_by_text(self):
        q = open_check(key='F9.8', source='parser:2 <script>unsafe()</script>', status='PARTIAL')
        other = open_check(key='F9.8',target='other',source='other:1')
        board = run('x',None,finding(),q,other)
        page = backlog.html(board).split('id="investigations"')[1].split('</section>')[0]
        self.assertIn('PARTIAL',page)
        self.assertNotIn('other:1',page)
        self.assertNotIn('<script>',page)
        self.assertIn('&lt;script&gt;',page)


class TaskAddress(unittest.TestCase):
    def setUp(self):
        self.notes,self.report = decoder()
        self.task = self.notes['tasks'][0]
        self.key = self.task['ref'].split('@')[0]

    def failure(self, at):
        self.task['at'] = at
        with self.assertRaises(ValueError) as result:
            brief.build(self.notes,self.report,PROJECT)
        message = str(result.exception)
        for value in ('T1','at',self.key):
            self.assertIn(value,message)
        return message

    def test_exact_range_wrong_file_adjacent_line_and_excluded_segment(self):
        for at in ('lib/decoder.py:12','lib/decoder.py:14'):
            self.task['at'] = at
            self.assertEqual(brief.build(self.notes,self.report,PROJECT)['causes'][0]['at'],at)
        adjacent = self.failure('lib/decoder.py:15')
        self.assertIn('lib/decoder.py:15',adjacent)
        self.assertIn('12-14',adjacent)
        self.assertIn('Address absent',self.failure('lib/mirror.py:13'))
        self.assertIn('file:line',self.failure('lib/decoder.py:0'))
        restricted = self.failure('lib/build/decoder.py:13')
        self.assertIn('restricted',restricted.lower())
        self.assertIn('--program',restricted)
        self.assertNotIn('lib/build',restricted)
        self.assertNotIn('12-14',restricted)

    def test_never_quote_untrusted_paths_or_observation_prose(self):
        for bad in ('lib/secrets/marker.py:8','../marker:5','/marker:9','https://marker:9',
                    'marker\ncontrol:4','marker\x1b[31m:3','lib/marker:1-2'):
            self.assertNotIn('marker',self.failure(bad))
        report = program(reviewed(waiting(dict(action(),source='lib/build/marker.py:4 · private prose'))),
                         report=True)
        notes = pick(report,at='marker.py:4')
        with self.assertRaisesRegex(ValueError, 'Address absent') as error:
            brief.build(notes,report,PROJECT)
        self.assertNotIn('private prose',str(error.exception))
        self.assertNotIn('lib/build',str(error.exception))

    def test_missing_location_stale_ref_and_second_task(self):
        del self.task['at']
        with self.assertRaisesRegex(ValueError,'T1.at'):
            brief.build(self.notes,self.report,PROJECT)
        self.task.update(at='lib/decoder.py:12',ref='not-a-ref <untrusted>')
        with self.assertRaisesRegex(ValueError,'T1.ref') as error:
            brief.build(self.notes,self.report,PROJECT)
        self.assertNotIn('untrusted',str(error.exception))
        self.notes = pick(self.report,'lib/decoder.py:15')
        self.notes['tasks'][0]['key'] = 'T2'
        self.notes['tasks'].insert(0,dict(self.task,ref='other'))
        with self.assertRaisesRegex(ValueError,'T2.at') as error:
            brief.build(self.notes,self.report,PROJECT)
        self.assertIn(self.key,str(error.exception))

    def test_cli_failure_localized_and_no_partial_report(self):
        self.task['at']='lib/decoder.py:15'
        self.notes['lang']='ru'
        with tempfile.TemporaryDirectory() as folder:
            paths=[]
            for name, data in [('export',self.report),('project',PROJECT)]:
                p=Path(folder)/name
                p.write_text(json.dumps(data),encoding='utf8')
                paths.append(str(p))
            cmd=[sys.executable,'-B',str(brief.pl.ROOT/'praxislint.py'),'brief','--markdown',
                 '--program',paths[0],'--project',paths[1]]
            result=subprocess.run(cmd,input=json.dumps(self.notes).encode(),capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertFalse(result.stdout)
        for part in ['T1',self.key,'lib/decoder.py:15','строк']:
            self.assertIn(part,result.stderr.decode('utf8'))
