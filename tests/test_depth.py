"""Static chain and recovery checks on local synthetic snapshots."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest
from unittest.mock import patch

import audit
import audit_view
import depth
import discovery
from program import program
from test_program import answer


def chain(key):
    stages={s:dict(at='routes.py:3',note=s+' <row>') for s in depth.BASE}
    stages['entry']=dict(mapped=True,note='mounted route')
    return dict(paths=[key],stages=stages)


class Depth(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.root=str(root)
        def git(*args):
            return subprocess.check_output(['git','-C',self.root,*args]).decode().strip()
        git('init','-q')
        (root/'routes.py').write_text('@api.get("/watch")\ndef get():\n    return deliver()\n'
            'def deliver():\n    save()\n    return 1\n')
        (root/'daemon.py').write_text('def email_job():\n    signal.signal(sig, stop)\n')
        (root/'secret.py').write_text('def hidden(): pass\n')
        git('add','.')
        git('-c','user.name=test','-c','user.email=t@example.org','commit','-qm','fixture')
        self.map=discovery.discover(self.root,git('rev-parse','HEAD'))
        (root/'routes.py').write_text('changed locally\n')

    def start(self,**kw):
        return program(self.map,mode='exhaustive',repo=self.root,width=8,**kw)

    def test_static_inventory_and_compatible_modes(self):
        preview=self.start(estimate=True)
        self.assertEqual(preview['depth']['mapped'],2)
        self.assertEqual(preview['depth']['probes'],dict(background=1,lifetime=1))
        self.assertEqual(preview['initial']['probe'],2)
        s=self.start()
        self.assertNotIn('secret.py',s['depthPlan']['bounds'])
        self.assertEqual(s['depthPlan']['bounds']['routes.py'],6)
        self.assertEqual(s['depthPlan']['targets']['E2']['hints'][-1],
                         dict(kind='dependency',at='routes.py:4',via='routes.py:3'))
        self.assertIsNone(program(self.map,mode='deep',repo=self.root,estimate=True)['depth'])
        self.assertIsNone(program(self.map,mode='exhaustive',estimate=True)['depth'])

    def test_partial_depth_with_pass_follow_up_and_resume(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for job in s['jobs']:
            row=answer(job)
            if job['role']=='trace':
                traces=[chain('E1'),chain('E2')]
                traces[0]['stages']['background']=dict(at='daemon.py:1',note='runs')
                traces[1]['stages']['failure']=dict(gap='timeout')
                row['traces']=traces
            else:
                row['probes']=[dict(key=p['key'],status='unknown',note='pending') for p in job['probes']]
            self.assertTrue(audit.validate_reply(job,row)['valid'])
            replies.append(row)
        s=program(s,replies,pause=True)
        self.assertEqual(program(s,report=True)['completion'],'PAUSED')
        s=program(s,resume=True)
        while s['phase']=='interim':
            s=program(s,list(map(answer,s['jobs'])))
        report=program(s,report=True)
        self.assertEqual(report['depthCoverage']['open'],['E2'])
        self.assertEqual(len(report['depthCoverage']['openProbes']),2)
        self.assertIn(dict(reason='incompleteTraces',count=1),report['blockers'])
        self.assertIn('&lt;row&gt;',audit_view.render(report))
        self.assertNotIn('<row>',audit_view.render(report))
        replies=[]
        for job in s['jobs']:
            row=answer(job)
            if 'depth' in job and 'E2' in job['depth']:
                self.assertEqual(job['depth']['E2']['focus'],['failure','lifetime'])
                row['traces']=[dict(paths=['E2'],stages=dict(
                    failure=dict(at='routes.py:4',note='retry'),
                    lifetime=dict(excluded=True,at='routes.py:3',note='single response')))]
            if 'probes' in job:
                row['probes']=[dict(key=p['key'],status='checked',note='handler',at=p['source'])
                               for p in job['probes']]
            replies.append(row)
        s=program(s,replies)
        progress=program(s,report=True)['depthCoverage']
        self.assertEqual(progress['complete'],2)
        self.assertFalse(progress['openProbes'])
        self.assertEqual(progress['stages']['lifetime'],
                         dict(observed=0,excluded=1,missing=0,conflict=0))
        self.assertEqual(progress['stages']['failure']['observed'],2)
        self.assertEqual(progress['paths']['E2']['excluded'],['lifetime'])

    def test_bad_locations_groups_and_exclusions(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        j=next(job for job in s['jobs'] if job['role']=='trace')
        for item in [dict(paths=['E3'],stages=chain('E1')['stages']),
                     dict(paths=['E1','E1'],stages=chain('E1')['stages']),
                     dict(paths=['E1'],stages={'handler':dict(at='routes.py:1',note='?',excluded=True)}),
                     dict(paths=['E1'],stages={'effect':dict(at='../x:1',note='x')}),
                     dict(paths=['E1'],stages={'entry':dict(mapped=1,note='x')}),
                     dict(paths=['E1'],stages={'fake':dict(gap='x')})]:
            with self.assertRaises(ValueError):
                audit.validate_reply(j,dict(answer(j),traces=[item]))
        for at in ('routes.py:7','secret.py:1','else.py:1','routes.py:0001'):
            with self.assertRaises(ValueError):
                program(s,[dict(answer(j),traces=[dict(paths=['E1'],stages={'effect':dict(at=at,note='x')})])])
        p=next(job for job in s['jobs'] if 'probes' in job)
        with self.assertRaises(ValueError):
            program(s,[dict(answer(p),probes=[dict(key='B99',status='checked',at='routes.py:1',note='seen')])])

    def test_conflict_keeps_stage_open(self):
        s=self.start(critical=['E1'])
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for j in s['jobs']:
            row=answer(j)
            if 'depth' in j:
                proof=chain('E1')
                if j['intent']=='independent':
                    proof['stages']['recovery']['excluded']=True
                row['traces']=[proof]
            replies.append(row)
        s=program(s,replies)
        self.assertEqual(depth.coverage(s)['paths']['E1']['conflicts'],['recovery'])
        report=program(s,report=True)
        self.assertEqual(report['conflicts'],0)
        self.assertEqual(report['completion'],'INCOMPLETE')
        import brief
        from test_review_status import linked
        data=linked(report,None)
        for view in (audit_view.render(report),brief.html(data),brief.markdown(data)):
            self.assertIn('Спор об этапе пути',view)
            self.assertIn('E1 · recovery',view)
            self.assertIn('Повтор не отменяет',view)

    def test_measured_per_field_and_unknown(self):
        s=self.start()
        a,b,c=s['jobs'][:3]
        self.assertFalse(program(s,report=True)['usage']['metrics'])
        for bad in ({},{'inputTokens':True},{'outputTokens':-1},{'other':33},{'costMicroUSD':0.1}):
            with self.assertRaises(ValueError):
                program(s,[dict(answer(a),usage=bad)])
        s=program(s,[dict(answer(a),usage={'inputTokens':0,'elapsedMs':40}),
                     dict(token=b['token'],unavailable='lost',usage={'elapsedMs':3}),answer(c)])
        self.assertEqual(program(s,report=True)['usage'],dict(assignments=3,metrics={
            'inputTokens':dict(sum=0,reported=1),'elapsedMs':dict(sum=43,reported=2)}))

    def test_go_binding_requires_unique_type(self):
        files={'a/routes.go':['ctrl := api.NewWidget()', 'r.GET("/x", ctrl.Get)'],
               'b/control.go':['func (c *Widget) Get() {', '  db.Commit()', '}']}
        p=dict(source='a/routes.go:2')
        ix=depth.definitions(files)
        h=depth.handler(p,files,ix)
        self.assertEqual(depth.hints(h,files,ix)[-1],dict(kind='effect',at='b/control.go:2'))
        files['c/copy.go']=files['b/control.go']
        self.assertIsNone(depth.handler(p,files,depth.definitions(files)))

    def test_revisit_only_open_points_and_incomplete_blind_reviews(self):
        s=self.start(critical=['E1'])
        with self.assertRaises(ValueError):
            program(s,revisit=True)
        while s['jobs']:
            replies=[]
            for job in s['jobs']:
                row=answer(job)
                if job['intent']=='trace':
                    row['traces']=[chain('E1'),chain('E2')]
                    row['traces'][0]['stages']['background']=dict(at='daemon.py:1',note='worker')
                    row['traces'][1]['stages']['lifetime']=dict(at='routes.py:3',note='stream')
                replies.append(row)
            s=program(s,replies)
        r=program(s,report=True)
        self.assertEqual(r['depthCoverage']['complete'],2)
        self.assertEqual(r['criticalRemaining'],['E1'])
        before=len(s['history'])
        s=program(s,revisit=True)
        self.assertEqual(len(s['history']),before)
        self.assertEqual([j['intent'] for j in s['jobs']],['independent','follow-up','probe','probe'])
        self.assertEqual(s['jobs'][1]['missingPromises'],['E2'])
        self.assertEqual(s['jobs'][1]['depth']['E2']['focus'],[])
        self.assertEqual(list(s['jobs'][0]['depth']),['E1'])
        self.assertNotIn('focus',s['jobs'][0]['depth']['E1'])

    def test_exhaustive_does_not_inherit_short_activity_preview(self):
        with patch('activity.MAX_PER_KIND',0):
            self.assertEqual(self.start(estimate=True)['depth']['probes'],
                             dict(background=1,lifetime=1))

    def test_one_observation_cannot_be_pasted_into_every_stage(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        job=next(j for j in s['jobs'] if j['role']=='trace')
        proof=chain('E1')
        proof['stages']['observable']=dict(at='routes.py:3',note=' Effect  <row> ')
        with self.assertRaisesRegex(ValueError,'each trace stage'):
            program(s,[dict(answer(job),traces=[proof])])

    def test_checked_probe_can_reveal_unmapped_operation(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        job=next(j for j in s['jobs'] if 'probes' in j)
        probe=job['probes'][0]
        result=dict(key=probe['key'],status='checked',unmapped=True,at=probe['source'],note='another job')
        with self.assertRaises(ValueError):
            program(s,[dict(answer(job),probes=[dict(result,status='excluded')])])
        s=program(s,[dict(answer(job),probes=[result])])
        report=program(s,report=True)
        self.assertEqual(report['depthCoverage']['unmapped'],[probe])
        self.assertNotIn(probe,report['depthCoverage']['openProbes'])
        self.assertIn(dict(reason='unmappedProbes',count=1),report['blockers'])
        self.assertIn('Уточните карту',audit_view.render(report))

    def test_retry_cannot_erase_off_map_operation(self):
        s=self.start()
        s=program(s,list(map(answer,s['jobs'])))
        failed=next(j for j in s['jobs'] if 'probes' in j)
        p=failed['probes'][0]
        observation=dict(key=p['key'],status='checked',at=p['source'],note='off-map')
        while s['jobs']:
            replies=[]
            for j in s['jobs']:
                if j==failed:
                    row=dict(token=j['token'],unavailable='interrupted')
                elif p in j.get('probes',[]):
                    row=dict(answer(j),probes=[dict(observation,unmapped=True)])
                else:
                    row=answer(j)
                replies.append(row)
            s=program(s,replies)
        s=program(s,retry=True)
        s=program(s,[dict(answer(s['jobs'][0]),probes=[dict(observation,note='seen')])])
        report=program(s,report=True)
        self.assertEqual(report['depthCoverage']['unmapped'],[p])
        self.assertIn('off-map',audit_view.render(report))
        self.assertIn(dict(reason='unmappedProbes',count=1),report['blockers'])

    def test_discovered_stage_extends_both_blind_reviews(self):
        s=self.start(critical=['E1'])
        s=program(s,list(map(answer,s['jobs'])))
        replies=[]
        for j in s['jobs']:
            row=answer(j)
            if 'depth' in j:
                proof=chain('E1')
                proof['stages']['background']=dict(at='daemon.py:1',note='job')
                if j['intent']=='trace':
                    proof['stages']['lifetime']=dict(at='daemon.py:2',note='shutdown')
                row['traces']=[proof]
            replies.append(row)
        s=program(s,replies)
        while s['phase']=='interim':
            s=program(s,list(map(answer,s['jobs'])))
        self.assertEqual(program(s,report=True)['criticalRemaining'],['E1'])
        pending=[j for j in s['jobs'] if j['intent']=='independent']
        self.assertEqual(len(pending),1)
        self.assertIn('lifetime',pending[0]['depth']['E1']['required'])
        self.assertNotIn('shutdown',str(pending[0]))

    def test_no_redundant_gap_job_after_blind_retries(self):
        from program import follow_up
        state=self.start(critical=['E1'])
        state['phase']='follow-up'
        report=dict(untouched=['E1'],unattempted=[],rules=[],areas=[])
        jobs=list(follow_up(state,report))
        self.assertEqual([j['intent'] for j in jobs if any(
            p['key']=='E1' for p in j.get('paths',[]))],['independent','independent'])
        report['unattempted']=[dict(id='DEV-001',paths=['E1'],scope='operation',target='sample')]
        jobs=list(follow_up(state,report))
        self.assertTrue(any(j.get('focus') for j in jobs if j['intent']=='follow-up'))
