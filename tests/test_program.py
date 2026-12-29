"""Program boundaries, checkpoint replay and coverage. All assignments are synthetic."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import audit
import bundle
import discovery
import program as engine
from program import program
from test_waves import plan, verdict
from test_audit import practice, proposal, sample


def answer(job):
    if job['role']=='practice':
        return practice(job)
    if job['role']=='verify':
        return verdict(job)
    paths=[p['key'] for p in job['paths']]
    return dict(token=job['token'],subjects=[
        dict(scope='operation',target='run',source='command:9',facts={'fallible':True},
             paths=paths,checks=[dict(id='DEV-001',status='PASS',source='app:15')])])


class Programs(unittest.TestCase):
    def test_preview_matches_reserved_slot_at_startup(self):
        with TemporaryDirectory() as root:
            def git(*args):
                return subprocess.check_output(['git','-C',root,*args],text=True).strip()
            git('init','-q')
            Path(root,'cli.py').write_text('print("hello")\n')
            git('add','cli.py')
            git('-c','user.name=test','-c','user.email=t@example.org','commit','-qm','fixture')
            m=discovery.discover(root,git('rev-parse','HEAD'))
            m['audit']['operations'].append(dict(component='cli',operation='greet',entries=[],
                paths=['run'],source='cli.py:1',effect='print',risk='low',reason='local output'))
            for width in (1,2,3):
                with self.subTest(width=width):
                    options=dict(mode='exhaustive',repo=root,limit=2,width=width)
                    preview=program(m,estimate=True,**options)
                    self.assertEqual(preview['initial'],dict(overview=1,trace=1))
                    self.assertEqual((preview['initialTotal'],preview['initialOverflow']),(2,0))
                    state=program(m,**options)
                    self.assertEqual([j['intent'] for j in state['jobs']],['overview'])
                    state=program(state,[practice(state['jobs'][0])])
                    self.assertEqual(state['phase'],'search')
                    self.assertEqual([j['intent'] for j in state['jobs']],['trace'])
                    self.assertEqual(preview['initialWaves'],state['round'])

    def test_preview_wave_budget_boundaries(self):
        for limit,waves,overflow in [(0,0,2),(1,1,1),(3,1,0)]:
            with self.subTest(limit=limit):
                preview=program(plan(1),mode='exhaustive',estimate=True,limit=limit,width=3)
                self.assertEqual((preview['initialTotal'],preview['initialOverflow']),(2,overflow))
                self.assertEqual(preview['initialWaves'],waves)

    def test_preview_reserves_reused_pass_without_sampling_it(self):
        p=plan(2)
        for sampled,limit,waves in [(True,4,0),(True,5,1),(False,5,2)]:
            with self.subTest(sampled=sampled,limit=limit):
                old=audit.audit(p,limit=5,width=3)
                old=audit.audit(old,[practice(j,sample()) if sampled and 'ARC' in j['areas']
                                     else practice(j) for j in old['jobs']])
                opts=dict(mode='exhaustive',reuse=old,size=1,width=2,limit=limit)
                state=engine.start(p,**opts)
                before=deepcopy(state)
                preview=engine.preview(state)
                self.assertEqual(state,before)
                self.assertEqual((preview['reused'],preview['initial']),(3,dict(trace=2)))
                self.assertEqual((preview['initialTotal'],preview['initialOverflow']),(2,5-limit))
                dispatched=program(p,**opts)
                for _ in range(waves):
                    self.assertEqual([j['intent'] for j in dispatched['jobs']],['trace'])
                    dispatched=program(dispatched,[dict(token=dispatched['jobs'][0]['token'],subjects=[])])
                self.assertEqual([j['role'] for j in dispatched['jobs']],['verify'] if sampled else [])
                self.assertEqual(preview['initialWaves'],waves)

    def test_preview_and_map_ceiling(self):
        p=plan(101)
        preview=program(p,estimate=True,mode='exhaustive',size=2,critical=['E1'])
        self.assertEqual(preview['initial'],dict(overview=8,trace=51,independent=1))
        self.assertEqual(preview['initialWaves'],30)
        self.assertIsNone(preview['limit'])
        self.assertEqual(program(p,mode='quick')['jobs'],[])
        for mode,n in [('deep',15),('standard',4),('full',40)]:
            self.assertEqual(program(p,mode=mode)['limit'],n)
        p['budget']=100
        self.assertEqual(program(p,mode='exhaustive')['limit'],100)
        for opts in [dict(limit=101),dict(limit=True),dict(width=9),dict(size=0),
                     dict(critical=['E1000']),dict(mode='quick',limit=1)]:
            with self.assertRaises(ValueError):
                program(p,**opts)
        with self.assertRaises(ValueError):
            program(program(p,limit=100),extend=1)

    def test_replay_grouped_paths_with_distinct_follow_up_questions(self):
        m=plan(2)
        for op,val in zip(m['audit']['operations'],[True,False]):
            op['facts']=[dict(key='critical',value=val,source='target')]
        s=program(m,mode='exhaustive',width=8,size=2)
        s=program(s,list(map(answer,s['jobs'])))
        job=next(j for j in s['jobs'] if j['role']=='trace')
        subject=sample('DEV-004','UNKNOWN',nextCheck='check defaults')
        subject.update(paths=['E1','E2'],scope='operation',facts={})
        reply=dict(token=job['token'],subjects=[subject])
        paused=program(s,[reply],pause=True)
        self.assertEqual(program(paused,report=True)['completion'],'PAUSED')
        self.assertEqual(program(paused,resume=True)['history'],paused['history'])
        subject['facts']={'configrisk':True}
        with self.assertRaisesRegex(ValueError,'split paths'):
            program(s,[reply])

    def test_pause_partial_replies_and_resume(self):
        s=program(plan(),width=2)
        a,b=map(answer,s['jobs'])
        t=program(s,[b],pause=True)
        self.assertEqual(program(t,report=True)['completion'],'PAUSED')
        self.assertEqual(program(t,resume=True)['jobs'],s['jobs'][:1])
        u=program(t,[a])
        self.assertEqual(u['jobs'],[])
        self.assertEqual(program(u,resume=True),program(s,[a,b]))
        with self.assertRaises(ValueError):
            program(t,[b])
        with self.assertRaises(ValueError):
            program(program(plan()),[a])
        with self.assertRaises(ValueError):
            program(t,limit=20)
        u['width']=5
        with self.assertRaises(ValueError):
            program(u)

    def test_context_checked_before_replies_recovery_and_export(self):
        m=plan(3)
        rev=m['audit']['revision']
        project=dict(id='batch',constraints=['one worker'],stage='Pilot')
        start=program(m,project=project,expected_revision=rev,mode='exhaustive')
        paused=program(start,pause=True)
        expected=dict(expected_revision=rev,project=dict(reversed(list(project.items()))))
        self.assertEqual(program(paused,resume=True),program(paused,resume=True,**expected))
        self.assertEqual(program(start,report=True),program(start,report=True,**expected))
        for options in [dict(replies=[answer(start['jobs'][0])]),dict(resume=True),
                        dict(questions=True),dict(report=True),dict(conflicts=True)]:
            with self.assertRaisesRegex(ValueError,'Revision changed'):
                program(paused,expected_revision='d'*40,project=project,**options)
            for actual in [None,dict(project,stage='Production'),dict(project,constraints=[])]:
                with self.assertRaisesRegex(ValueError,'Project context'):
                    program(paused,expected_revision=rev,project=actual,**options)
        with self.assertRaisesRegex(ValueError,'Project context'):
            program(paused,resume=True,expected_revision=rev)
        self.assertFalse(paused['history'])
        self.assertTrue(paused['paused'])

    def test_revision_matches_intended_map_and_catalog(self):
        from unittest.mock import patch
        m=plan(1)
        rev=m['audit']['revision']
        for wrong in ['',' ',True,rev[:8],'0'*40]:
            with self.assertRaisesRegex(ValueError,'Revision changed'):
                program(m,expected_revision=wrong)
        saved=program(m,expected_revision=rev,pause=True)
        with self.assertRaisesRegex(ValueError,'Project context'):
            program(saved,project=dict(id='new'),resume=True)
        with patch.object(engine.pl,'digest',return_value='0'*64):
            with self.assertRaisesRegex(ValueError,'Changed catalog'):
                program(saved,resume=True,expected_revision=rev)

    def test_policy_and_full_snapshot_guards(self):
        m=plan(1)
        m['audit']['adopted']=['DEV-001']
        saved=program(m,pause=True)
        self.assertEqual(program(saved,resume=True,expected_map=deepcopy(m)),program(saved,resume=True))
        changed=deepcopy(m)
        changed['audit']['adopted']=[]
        with self.assertRaisesRegex(ValueError,'Map or policy'):
            program(saved,expected_map=changed,resume=True)
        for ref in ('HEAD','main','ab12','b'*40,'a'*64):
            sample=plan(1)
            sample['audit']['revision']=sample['inventory']['revision']=ref
            sample['inventoryDigest']=engine.fingerprint(sample['inventory'])
            saved=program(sample,pause=True)
            if len(ref)<40:
                with self.assertRaisesRegex(ValueError,'Revision changed'):
                    program(saved,resume=True,expected_revision=ref)
            else:
                self.assertEqual(program(saved,resume=True,expected_revision=ref),program(saved,resume=True))

    def test_multi_phase_interruption_matches_continuous(self):
        from test_flows import respond, operation
        import flows
        m=plan(7)
        rev=m['audit']['revision']
        s=program(m,mode='exhaustive',width=3)
        phases=set()
        def drain(s,ask=False):
            for _ in range(40):
                if not s['jobs']:
                    return s
                phases.add(s['phase'])
                replies=[respond(j) for j in s['jobs']]
                if ask:
                    for r in replies:
                        if 'results' in r:
                            r['results'][0]=dict(case='interruption',source='job:3',nextCheck='Check receipt')
                t=program(s,replies[:1],pause=True)
                self.assertEqual(program(t,report=True)['completion'],'PAUSED')
                t=json.loads(json.dumps(t))
                resumed=program(t,replies[1:],resume=True,expected_revision=rev)
                s=program(s,replies)
                self.assertEqual(s,resumed)
            self.fail('Unexpected retry loop')
        s=drain(s)
        doc=flows.compile_map(m,[operation(risk='medium')])
        s=drain(program(s,flows=doc),ask=True)
        s=drain(program(s,questions=True,expected_revision=rev))
        self.assertTrue({'search','interim','follow-up','scenarios','recovery'}<=phases)
        self.assertEqual(len(s['history']),len({row['job']['token'] for row in s['history']}))
        self.assertEqual(program(s,report=True)['scenarioCoverage']['counts'],{'PASS':4})

    def test_100_jobs_no_global_cap_or_duplicate_tokens(self):
        s=program(plan(92),mode='exhaustive',size=1,width=8)
        tokens=set()
        while s['phase']=='search':
            self.assertLessEqual(len(s['jobs']),8)
            for job in s['jobs']:
                self.assertNotIn(job['token'],tokens)
                tokens.add(job['token'])
            s=program(s,[answer(j) for j in reversed(s['jobs'])])
        self.assertEqual(len(tokens),100)
        self.assertEqual(s['phase'],'interim')
        s=program(s,list(map(answer,s['jobs'])))
        report=program(s,report=True)
        self.assertEqual(report['started'],92)
        self.assertEqual(report['used'],101)
        self.assertEqual(report['completion'],'INCOMPLETE')
        self.assertTrue(all(j['intent']=='follow-up' for j in s['jobs']))
        self.assertTrue(report['unattempted'])

    def test_sampled_pass_disputed(self):
        s=program(plan(0),mode='deep',width=3,limit=4)
        jobs=s['jobs']
        s=program(s,[practice(jobs[0],sample()),*map(answer,jobs[1:])])
        while s['jobs'] and s['jobs'][0]['role']!='verify':
            s=program(s,list(map(answer,s['jobs'])))
        if not s['jobs']:
            s=program(s,extend=30)
            while s['jobs'] and s['jobs'][0]['role']!='verify':
                s=program(s,list(map(answer,s['jobs'])))
        self.assertTrue(s['samples'])
        s=program(s,[verdict(s['jobs'][0],'disputed')])
        row=program(s,report=True)['checks'][0]
        self.assertEqual((row['status'],row['category']),('UNKNOWN','question'))

    def test_priority_reservation_and_extension(self):
        s=program(plan(1),width=1,limit=2)
        s=program(s,[practice(s['jobs'][0],proposal())])
        self.assertEqual(s['jobs'][0]['role'],'verify')
        t=program(s,[answer(s['jobs'][0])])
        self.assertEqual(t['status'],'limited')
        self.assertEqual(program(t,report=True)['checks'][0]['decision'],'confirmed')
        u=program(t,extend=2)
        self.assertEqual(u['jobs'][0]['role'],'trace')
        self.assertEqual(u['jobs'][0]['number'],3)

    def test_conflict_is_a_question_and_independent_is_blind(self):
        s=program(plan(1),mode='standard',critical=['E1'],width=3)
        overview,first,second=s['jobs']
        self.assertNotIn('claims',second)
        self.assertNotEqual(first['token'],second['token'])
        neg=answer(second)
        neg['subjects'][0]['checks'][0].update(status='FAIL',category='risk',priority='P2',
               cause='bad exit code',consequence='silent failure',fix='return error',
               acceptance='failure visible, success unchanged')
        t=program(s,[answer(overview),answer(first),neg])
        report=program(t,report=True)
        self.assertEqual(report['conflicts'],1)
        self.assertTrue(all(r['category']=='question' for r in report['checks']))
        self.assertEqual(report['criticalRemaining'],[])

    def test_critical_requires_two_results_and_unavailable_is_not_success(self):
        p=plan(1)
        p['audit']['operations'][0]['facts']=[dict(key='critical',value=True,source='owner')]
        s=program(p,mode='standard',width=4)
        self.assertEqual(s['critical'],['E1'])
        a,b,c=s['jobs']
        t=program(s,[answer(a),answer(b),dict(token=c['token'],unavailable='offline')])
        report=program(t,report=True)
        self.assertEqual(report['criticalRemaining'],['E1'])
        self.assertEqual(report['completion'],'INCOMPLETE')
        self.assertEqual(report['unavailable'],['offline'])

    def test_reuse_exact_map_and_catalog_only(self):
        p=plan(3)
        legacy=audit.audit(p,limit=5,width=3)
        legacy=audit.audit(legacy,list(map(answer,legacy['jobs'])))
        s=program(p,mode='exhaustive',reuse=legacy)
        self.assertEqual(s['reused'],3)
        self.assertEqual(s['jobs'][0]['number'],4)
        self.assertEqual(s['jobs'][0]['role'],'trace')
        with self.assertRaises(ValueError):
            program(plan(4),reuse=legacy)
        legacy['history'][0]['job']['areas'].pop()
        with self.assertRaises(ValueError):
            program(p,reuse=legacy)

    def test_skill_end_to_end_and_profile_isolation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            bundle.build(root/'skill.zip')
            with ZipFile(root/'skill.zip') as z:
                z.extractall(root)
            def run(data,*args):
                return subprocess.check_output([sys.executable,'-I',
                    root/'praxislint-review/scripts/runner.py',*args],cwd=tmp,
                    input=json.dumps(data).encode()).decode()
            path=Path(engine.__file__).parent/'examples/project.json'
            s=json.loads(run(plan(),'program','--mode','exhaustive','--project',path))
            paused=json.loads(run(s,'program','--pause'))
            rev=s['plan']['audit']['revision']
            (root/'map.json').write_text(json.dumps(plan()))
            self.assertEqual(s,json.loads(run(paused,'program','--resume','--revision',rev,
                                              '--expect-map','map.json','--project',path)))
            job=s['jobs'][0]
            self.assertNotIn('decisions',job['profile'])
            self.assertNotIn('I-platform',json.dumps(job))
            (root/'job.json').write_text(json.dumps(job))
            self.assertTrue(json.loads(run(answer(job),'audit','--validate','job.json'))['valid'])
            report=json.loads(run(s,'program','--export'))
            self.assertIn('INCOMPLETE',run(s,'program','--html'))
            self.assertEqual(report['format'],'praxislint-report-1')
            out=json.loads(run(report,'backlog','--project',path))
            self.assertEqual(out['items'][0]['lane'],'deferred')
            self.assertIn('Kubernetes',run(report,'backlog','--project',path,'--markdown'))
            self.assertIn('Kubernetes',run(report,'backlog','--project',path,'--html'))

    def test_complete_requires_all_known_checks_and_accepted_sample(self):
        # Artificial closed world. Never assign absent real facts to False.
        import praxislint as pl
        from assessment import match
        facts,_,rules,_=pl.load()
        negative=dict.fromkeys(facts,False)
        p=plan(1)
        p['audit']['operations'][0].update(source='app:1',effect='print',risk='low',reason='read')
        s=program(p,mode='exhaustive',width=8)
        replies=[]
        for job in s['jobs']:
            groups={}
            for r in rules:
                if audit.prefix(r['id']) not in job['areas']:
                    continue
                scope=r['scopes'][0]
                sub=groups.setdefault(scope,dict(scope=scope,target={'component':'test','operation':'demo'}.get(scope,scope),source='scenario',
                    facts=negative,complete=True,eventSource='fixture',checks=[]))
                level=match(r,negative,set(),True,'audit')['level']
                sub['checks'].append(dict(id=r['id'],status='N/A' if level=='na' else 'PASS',
                                          source='fixture'))
            replies.append(practice(job,*groups.values()))
        s=program(s,replies)
        def close_job(j,paths):
            checks=[dict(id=key,status='PASS',source='fixture') for key in ('TST-001','SEC-001')]
            if paths:
                for rule in rules:
                    if rule['scopes'][0]=='operation' and rule['id'] not in ('TST-001','SEC-001'):
                        level=match(rule,negative,set(),True,'audit')['level']
                        checks.append(dict(id=rule['id'],status='N/A' if level=='na' else 'PASS',source='fixture'))
            return dict(token=j['token'],subjects=[dict(scope='operation',target='demo',source='fixture',
                        paths=paths,facts=negative,complete=True,eventSource='fixture',checks=checks)])
        while s['phase'] not in ('verify','interim'):
            self.assertTrue(s['jobs'])
            replies=[]
            for j in s['jobs']:
                if j['role']=='trace':
                    replies.append(close_job(j,['E1']))
                else:
                    checks=close_job(j,[])['subjects'][0]
                    checks['checks']=[r for r in checks['checks'] if audit.prefix(r['id']) in j['areas']]
                    replies.append(practice(j,checks))
            s=program(s,replies)
        self.assertEqual(program(s,report=True)['completion'],'INCOMPLETE')
        for decision,expected in [('confirmed','COMPLETE'),('unknown','COMPLETE_WITH_GAPS')]:
            t=program(s,[verdict(j,decision) for j in s['jobs']])
            while t['jobs']:
                replies=[]
                for j in t['jobs']:
                    self.assertEqual(j['role'],'practice')
                    sub=close_job(j,[])['subjects'][0]
                    sub['checks']=[c for c in sub['checks'] if audit.prefix(c['id']) in j['areas']]
                    replies.append(practice(j,sub))
                t=program(t,replies)
            result=program(t,report=True)
            self.assertEqual(result['completion'],expected,result['blockers'])
            if expected=='COMPLETE':
                control=program(t,auto_continue=3)
                self.assertEqual(control['history'],t['history'])
                self.assertFalse(control['jobs'])
                info=program(control,report=True)['continuation']
                self.assertEqual(info['stopReason'],'covered')
                self.assertEqual(info['passes'],0)
            self.assertEqual(len(result['pathCoverage']),1)

    def test_retry_unavailable_with_new_token(self):
        s=program(plan(0),mode='standard',limit=2)
        s=program(s,[practice(s['jobs'][0],proposal())])
        j=s['jobs'][0]
        s=program(s,[dict(token=j['token'],unavailable='offline')])
        self.assertEqual(program(s,report=True)['missingVerdicts'],['F1.1'])
        s=program(s,extend=1,retry=True)
        new=s['jobs'][0]
        self.assertNotEqual(new['token'],j['token'])
        self.assertEqual(new['retryOf'],j['number'])
        with self.assertRaises(ValueError):
            program(s,[answer(j)])
        self.assertTrue(audit.validate_reply(new,answer(new))['valid'])
        s=program(s,[answer(new)])
        result=program(s,report=True)
        self.assertEqual(result['missingVerdicts'],[])
        self.assertEqual(result['unavailable'],[])
        self.assertEqual(result['checks'][0]['status'],'FAIL')
        self.assertIn('unavailable',s['history'][1]['reply'])

    def test_reserve_last_slot_for_sample_and_report_history_limits(self):
        p=plan(1)
        history=dict(shallow=True,truncated=True,commits=[],changes=[],filtered=2,omitted=30)
        sources=dict(revision='b'*40,base='c'*40,history=history,stats={'binary':1},
                     sources=[],profileHints=[])
        s=program(p,mode='deep',limit=4,width=2,sources=sources)
        while s['jobs']:
            s=program(s,list(map(answer,s['jobs'])))
        report=program(s,report=True)
        self.assertTrue(report['samples'])
        self.assertTrue(report['limitedEvidence'])
        self.assertEqual(report['historyStats']['omitted'],30)
        self.assertEqual(report['historyStats']['base'],'c'*40)
        self.assertEqual(s['history'][-1]['job']['role'],'verify')

    def test_follow_up_cannot_replace_a_blind_second_review(self):
        s=program(plan(1),mode='exhaustive',width=8,critical=['E1'])
        s=program(s,list(map(answer,s['jobs'])))
        a,b=s['jobs']
        s=program(s,[answer(a),dict(token=b['token'],subjects=[])])
        s=program(s,list(map(answer,s['jobs'])))
        independent=[j for j in s['jobs'] if j['intent']=='independent']
        self.assertEqual(len(independent),1)
        self.assertNotIn('contexts',independent[0])
        self.assertNotIn('focus',independent[0])
        replies=[answer(j) if j not in independent else dict(token=j['token'],subjects=[])
                 for j in s['jobs']]
        t=program(s,replies)
        self.assertEqual(program(t,report=True)['criticalRemaining'],['E1'])

    def test_exclusion_against_known_requirement_is_a_disputed_attempt(self):
        s=program(plan(0),mode='exhaustive',width=8)
        replies=[]
        for j in s['jobs']:
            if 'ARC' in j['areas']:
                sub=sample()
                sub.update(source='design:11',facts={'boundary':True,'multi':True})
                replies.append(practice(j,sub))
            else:
                replies.append(answer(j))
        s=program(s,replies)
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for j in s['jobs']:
            if 'ARC' in j['areas']:
                sub=sample('ARC-002','N/A')
                sub.update(source='deployment:3',facts={'multi':False})
                replies.append(practice(j,sub))
            else:
                replies.append(answer(j))
        r=program(program(s,replies),report=True)
        self.assertEqual(r['applicabilityConflicts'],1)
        row=next(c for c in r['checks'] if c['id']=='ARC-002')
        self.assertEqual((row['reportedStatus'],row['status']),('N/A','UNKNOWN'))
        self.assertIn('design:11',row['nextCheck'])
        self.assertEqual(row['profileSource'],'deployment:3')
        self.assertTrue(any(g['id']=='ARC-002' for g in r['gaps']))
        self.assertFalse(any(g['id']=='ARC-002' for g in r['unattempted']))
