from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import audit
import audit_view
import bundle
import flows
from program import program
from test_program import answer
from test_waves import plan, verdict


def operation(**kwargs):
    data=dict(id='ship',name='Ship an order',paths=['E1','E2'],effect='one delivery',
              source='README:4',risk='high',reason='irreversible',
              stages=[dict(name='register',source='api:10'),dict(name='send',source='job:3')],
              traits=['remote','retry','handoff'])
    return dict(data,**kwargs)


def respond(job):
    if job.get('intent')!='scenario':
        return answer(job)
    result=answer(job)
    result['results']=[dict(case=case['id'],source='api:4, job:3',fault='retry',
                            persisted='intent',observed='pending',recovery='same id',
                            counterexample='another order',checks=[dict(path='E1',id='DEV-001')])
                       for case in job['scenarios']]
    return result


def progress(s):
    for _ in range(50):
        if not s['jobs']:
            return s
        s=program(s,[respond(j) for j in s['jobs']])
    raise AssertionError('Unbounded queue')


class Flows(unittest.TestCase):
    def test_missing_entries_guide_map_selection(self):
        # Only display bounded, canonical entry IDs from untrusted input.
        for paths,expected in [(['E2','E1','E8','project-note'], 'E2, E8'),
                               (['E1','project-note'], None), ([],None)]:
            with self.assertRaises(ValueError) as ctx:
                flows.compile_map(plan(1),[operation(paths=paths)])
            msg=str(ctx.exception)
            self.assertIn('Unknown or empty operation paths',msg)
            self.assertNotIn('project-note',msg)
            if expected:
                self.assertIn(expected,msg)
                self.assertNotIn('E1',msg)
        with self.assertRaises(ValueError) as ctx:
            flows.compile_map(plan(1),[operation(paths=['E'+str(i) for i in range(2,50)])])
        self.assertNotIn('E49',str(ctx.exception))
        with self.assertRaisesRegex(ValueError, 'Missing entries E2'):
            flows.compile_map(plan(1),[operation(evidence=[])])

    def test_discovery_is_only_a_hint_and_a_path_can_be_shared(self):
        p=plan(3)
        self.assertFalse(flows.compile_map(p,[])['flows'])
        second=operation(id='return',paths=['E2'],traits=['batch','artifact'])
        doc=flows.compile_map(p,[operation(),second])
        self.assertEqual(doc['shared'],['E2'])
        self.assertEqual(doc['unassigned'],['E3'])
        self.assertEqual(doc['entries'][1]['operations'],['ship','return'])
        self.assertEqual(doc['scenarios'],7)
        self.assertNotIn('delivery',[c['id'] for c in flows.scenarios(second)])
        self.assertEqual(len(flows.scenarios(operation(traits=[]))),1)
        self.assertIn('readback',[c['id'] for c in flows.scenarios(second)])
        self.assertIn('E3',flows.html(doc))

    def test_invalid_proposals_and_stale_map(self):
        p=plan(2)
        for params in (dict(id='X'),dict(paths=[]),dict(paths=['E99']),dict(paths=['E1','E1']),
                       dict(traits=['none']),dict(stages=[]),dict(reason=' '),dict(risk='unknown')):
            with self.assertRaises(ValueError):
                flows.compile_map(p,[operation(**params)])
        with self.assertRaises(ValueError):
            flows.compile_map(p,[operation(),operation()])
        doc=flows.compile_map(p,[operation()])
        for args in (dict(size=1),dict(mode='quick'),dict(mode='standard')):
            with self.assertRaises(ValueError):
                program(p,flows=doc,**args)
        p['audit']['operations'][0]['component']='changed'
        with self.assertRaises(ValueError):
            program(p,flows=doc)
        doc['flows'][0]['traits']=[]
        with self.assertRaises(ValueError):
            program(plan(2),flows=doc)

    def test_schedule_and_answer_contract(self):
        p=plan(2)
        doc=flows.compile_map(p,[operation()])
        preview=program(p,flows=doc,estimate=True)
        self.assertEqual(preview['scenarios'],4)
        self.assertEqual(preview['critical'],['E1','E2'])
        s=program(p,width=8,flows=doc)
        j=next(j for j in s['jobs'] if j['intent']=='scenario')
        a=respond(j)
        self.assertTrue(audit.validate_reply(j,a)['valid'])
        bad=[]
        for name in ('checks','fault','source','counterexample','recovery','persisted','observed'):
            b=deepcopy(a)
            del b['results'][0][name]
            bad.append(b)
        for field in ('id','path'):
            b=deepcopy(a)
            b['results'][0]['checks'][0][field]='missing'
            bad.append(b)
        bad.append(dict(a,results=a['results'][:-1]))
        bad.append(dict(a,results=a['results']+[a['results'][0]]))
        for b in bad:
            with self.assertRaises(ValueError):
                audit.validate_reply(j,b)
        a['results'][0]=dict(case='interruption',source='handoff:44',nextCheck='receipt?')
        s=program(s,[a])
        report=program(s,report=True)
        self.assertEqual(report['scenarioCoverage']['counts'],dict(UNKNOWN=1,PASS=3))
        self.assertEqual(report['scenarioCoverage']['open'],1)
        self.assertIn('receipt?',audit_view.render(report))
        import backlog
        import evidence_requests
        handoff=backlog.build(report,dict(id='demo'))
        question=next(r for r in handoff['questions'] if r.get('flow')=='ship')
        self.assertEqual(question['id'],'scenario/interruption')
        self.assertIn('receipt?',evidence_requests.markdown(evidence_requests.build(handoff)))

    def test_question_counts_keep_scenarios_separate(self):
        p=plan(2)
        plain=audit_view.render(program(program(p),report=True))
        self.assertNotIn('href="#scenarios"',plain)
        self.assertIn('Открытые вопросы · 0',plain)
        state=program(p,width=8,flows=flows.compile_map(p,[operation()]))
        job=next(j for j in state['jobs'] if j['intent']=='scenario')
        for status,unlinked,questions,opened in [('PASS',True,0,1),('UNKNOWN',True,1,4),('PASS',False,0,0)]:
            with self.subTest(status=status,unlinked=unlinked):
                reply=respond(job)
                if status=='UNKNOWN':
                    reply['subjects'][0]['checks'][0].update(status=status,nextCheck='Compare delivery log')
                if unlinked:
                    reply['results'][0]=dict(case='interruption',source='handoff:44',nextCheck='receipt?')
                report=program(program(state,[reply]),report=True)
                sc=report['scenarioCoverage']
                self.assertEqual((sc['open'],sc['total']),(opened,4))
                self.assertEqual(len(report['checks']),1)
                self.assertEqual(sc['results'][-1]['refs'],[report['checks'][0]['key']])
                self.assertEqual(sc['results'][-2]['refs'],sc['results'][-1]['refs'])
                saved=deepcopy(report)
                page=audit_view.render(report)
                self.assertEqual(report,saved)
                metrics=page.split('<div class="metrics">')[1].split('</div></div>')[0]
                section=page.split('<h2 id="questions">')[1].split('<h2 id="strengths">')[0]
                self.assertIn(f'<b>{questions}</b><a href="#questions">Открытые вопросы по проверкам и адресам</a>',metrics)
                self.assertIn(f'<b>{opened} из 4</b><a href="#scenarios">Открытые вопросы по сценариям</a>',metrics)
                self.assertIn(f'Открытые вопросы по проверкам и адресам · {questions}',section)
                self.assertIn(f'href="#scenarios">Открытые вопросы по сценариям · {opened} из 4</a>',section)
                self.assertEqual(page.count('id="scenarios"'),1)
                if unlinked:
                    self.assertIn('receipt?',page.split('id="scenarios"')[1])

    def test_continuation_keeps_old_evidence_and_projects_disputed_claim(self):
        p=plan(2)
        s=progress(program(p,mode='exhaustive',width=8))
        saved=deepcopy(s)
        doc=flows.compile_map(p,[operation()])
        t=program(s,flows=doc)
        self.assertEqual(t['history'],saved['history'])
        self.assertEqual(s,saved)
        self.assertEqual(program(t,report=True)['scenarioCoverage']['counts'],{'SKIPPED':4})
        with self.assertRaises(ValueError):
            program(t,flows=doc)
        self.assertFalse(any('claims' in j for j in t['jobs']))
        j=t['jobs'][0]
        a=respond(j)
        a['subjects'][0]['checks'][0].update(status='FAIL',category='risk',priority='P1',
                cause='no receipt',consequence='double send',fix='record',acceptance='one delivery')
        # The earlier trace disagrees on the same object. A new verdict cannot erase the conflict.
        u=program(t,[a]+[respond(x) for x in t['jobs'][1:]])
        self.assertTrue(u['jobs'])
        while u['phase']=='scenario-gaps' and u['jobs']:
            u=program(u,[answer(v) for v in u['jobs']])
        self.assertEqual(u['phase'],'verify')
        u=program(u,[verdict(v,'disputed') for v in u['jobs']])
        report=program(u,report=True)
        self.assertEqual(report['scenarioCoverage']['counts'],dict(UNKNOWN=4))
        self.assertEqual(report['missingVerdicts'],[])
        self.assertGreater(report['conflicts'],0)
        disputed=next(r for r in report['checks'] if r.get('flow')=='ship')
        self.assertTrue(disputed['relatedChecks'])
        self.assertEqual(disputed['independentReview']['decision'],'disputed')
        self.assertIn(disputed['relatedChecks'][0],disputed['nextCheck'])
        self.assertNotIn('priority',disputed)

    def test_failed_scenario_retries_with_its_contract(self):
        p=plan(2)
        s=progress(program(p,mode='exhaustive',width=8))
        doc=flows.compile_map(p,[operation(risk='medium')])
        s=program(s,flows=doc)
        j=s['jobs'][0]
        s=program(s,[dict(token=j['token'],unavailable='offline')])
        self.assertIn('skippedScenarios',[x['reason'] for x in program(s,report=True)['blockers']])
        s=program(progress(s),retry=True)
        self.assertEqual(s['jobs'][0]['scenarios'],j['scenarios'])
        self.assertNotEqual(s['jobs'][0]['token'],j['token'])
        self.assertEqual(program(progress(s),report=True)['scenarioCoverage']['counts'],dict(PASS=4))

    def test_packaged_interface_escapes_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            bundle.build(root/'kit.zip')
            with ZipFile(root/'kit.zip') as z:
                z.extractall(root)
            def run(data,*args):
                return subprocess.check_output([sys.executable,'-I',
                    root/'praxislint-review/scripts/runner.py',*args],cwd=tmp,
                    input=json.dumps(data).encode()).decode()
            (root/'ops.json').write_text(json.dumps([operation(name='<script>')]))
            data=run(plan(2),'flows','--operations','ops.json')
            (root/'flows.json').write_text(data)
            self.assertIn('&lt;script&gt;',run(plan(2),'flows','--operations','ops.json','--html'))
            s=json.loads(run(plan(2),'program','--flows','flows.json','--width','8'))
            self.assertIn('&lt;script&gt;',run(s,'program','--html'))
            self.assertNotIn('<script>',run(s,'program','--html'))

    def test_incomplete_and_wrong_scope_cannot_pass_a_business_operation(self):
        from test_audit import sample
        p=plan(2)
        doc=flows.compile_map(p,[operation()])
        for wrong_scope in (True,False):
            s=program(p,flows=doc,width=8)
            replies=[]
            for j in s['jobs']:
                r=respond(j)
                if j['role']=='trace':
                    if wrong_scope:
                        r['subjects']=[dict(sample(),paths=['E1','E2'])]
                        for row in r.get('results',[]):
                            row['checks']=[dict(path='E1',id='ARC-001')]
                    else:
                        r['subjects'][0]['paths']=['E1']
                replies.append(r)
            t=program(s,replies)
            view=program(t,report=True)
            self.assertEqual(view['untouched'],['E1','E2'] if wrong_scope else ['E2'])
            self.assertEqual(view['criticalRemaining'],view['untouched'])
            self.assertEqual(view['scenarioCoverage']['open'],4)
            self.assertNotIn('PASS',view['scenarioCoverage']['counts'])
            self.assertEqual([x['path'] for x in view['scenarioCoverage']['untraced']],view['untouched'])

    def test_paths_cannot_disappear_through_normalization(self):
        p=plan(1)
        p['audit']['operations'][0]['paths']=[' E1 ']
        with self.assertRaisesRegex(ValueError,'Non-canonical'):
            flows.compile_map(p,[])

    def test_mixed_scope_failure_keeps_scenario_open(self):
        from test_audit import sample
        p=plan(2)
        s=program(p,width=8,flows=flows.compile_map(p,[operation()]))
        j=next(j for j in s['jobs'] if j['intent']=='scenario')
        a=respond(j)
        other=dict(sample(),paths=['E1'])
        other['checks'][0].update(status='FAIL',category='risk',priority='P2',
                 cause='different issue',consequence='impact',fix='repair',acceptance='check')
        a['subjects'].append(other)
        a['results'][0]['checks'].append(dict(path='E1',id='ARC-001'))
        report=program(program(s,[a]),report=True)
        self.assertEqual(report['scenarioCoverage']['counts'],dict(PARTIAL=1,PASS=3))
        self.assertEqual(report['scenarioCoverage']['open'],1)

    def test_link_to_one_input_cannot_certify_other_inputs(self):
        p=plan(2)
        s=program(p,width=8,flows=flows.compile_map(p,[operation()]))
        j=next(j for j in s['jobs'] if j['intent']=='scenario')
        a=respond(j)
        first=a['subjects'][0]
        first['paths']=['E1']
        second=dict(first,paths=['E2'],checks=[dict(id='DEV-001',status='UNKNOWN',
                    source='app:20',nextCheck='receipt?')])
        a['subjects'].append(second)
        import backlog
        report=program(program(s,[a]),report=True)
        missing=[q for q in backlog.build(report,dict(id='demo'))['questions'] if q['id'].startswith('scenario/')]
        self.assertEqual([q['paths'] for q in missing],[['E2']]*4)
        sc=report['scenarioCoverage']
        self.assertEqual(sc['counts'],dict(PARTIAL=4))
        self.assertTrue(all(r['unlinked']==['E2'] for r in sc['results']))
        self.assertEqual(sc['open'],4)
        self.assertFalse(sc['untraced'])

    def test_shared_entry_is_not_a_shared_guarantee(self):
        p=plan(2)
        s=program(p,width=8,flows=flows.compile_map(p,[operation(),operation(id='return')]))
        jobs=[j for j in s['jobs'] if j['intent']=='scenario']
        a,b=map(respond,jobs)
        b['subjects'][0]['checks'][0].update(status='FAIL',category='risk',priority='P2',
                    cause='missing receipt',consequence='double return',fix='store',acceptance='replay')
        def results():
            return program(program(s,[a,b]),report=True)['scenarioCoverage']['counts']
        self.assertEqual(results(),dict(UNKNOWN=8))
        b['subjects'][0]['target']='return workflow'
        self.assertEqual(results(),dict(FAIL=4,PASS=4))

    def test_system_observation_cannot_fill_operation_gap(self):
        p=plan(1)
        s=program(p,width=8,flows=flows.compile_map(p,[operation(paths=['E1'])]))
        j=next(j for j in s['jobs'] if j['intent']=='scenario')
        a=respond(j)
        a['subjects'][0]['facts']['critical']=True
        a['subjects'].append(dict(scope='system',target='all',paths=['E1'],source='README:1',
            facts=dict(critical=True),checks=[dict(id='ARC-007',status='PASS',source='doc:3')]))
        report=program(program(s,[a]),report=True)
        self.assertEqual([g['scope'] for g in report['unattempted'] if g['id']=='ARC-007'],['operation'])

    def test_late_map_rechecks_inconclusive_critical_review_once(self):
        p=plan(2)
        original=progress(program(p,mode='exhaustive',width=8))
        s=program(original,flows=flows.compile_map(p,[operation()]))
        def inconclusive(j):
            result=respond(j)
            if j['intent']=='independent':
                result['subjects'][0]['checks'][0].update(status='PARTIAL',nextCheck='trace')
            return result
        s=program(s,[inconclusive(j) for j in s['jobs']])
        self.assertEqual(s['phase'],'scenario-gaps')
        self.assertTrue(any(j['intent']=='independent' for j in s['jobs']))
        self.assertEqual(program(s,report=True)['criticalRemaining'],['E1','E2'])
        t=progress(program(s,[inconclusive(j) for j in s['jobs']]))
        self.assertEqual(t['status'],'stopped')
        self.assertEqual(program(t,report=True)['completion'],'INCOMPLETE')
        self.assertFalse(program(progress(s),report=True)['criticalRemaining'])
