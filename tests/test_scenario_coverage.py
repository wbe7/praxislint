"""A batch sink reports success despite a failed flush."""
from copy import deepcopy
import json
import unittest
import audit_view
import brief
import roadmap
from test_handoff import confirmed
from program import program
import flows
from test_program import answer,plan
import revise
import backlog

PROJECT={'id':'sink'}
RULE='DEV-001'
TERM=dict(id=RULE, promise='Signal failure if the final flush fails', source='spec.md:9')


def risk(aspect, acceptance, **overrides):
    c=dict(id=RULE, status='FAIL', category='risk', priority='P1',source='sink.py:8',
           cause='flush result ignored', consequence='caller acknowledges unsaved batch',
           fix='propagate flush errors',acceptance=acceptance)
    if aspect:
        c['aspect']=aspect
    c.update(overrides)
    return c


def group(keys, condition):
    return dict(checks=keys,operation='store',stage='flush',condition=condition,promise=TERM['promise'],source='spec.md:9')

def sample(split=False, old_aspect='commit', missing=False, conditions=None, verdict='confirmed', **changes):
    mapping=plan(1)
    flow=dict(id='ingest',name='Ingest records',paths=['E1'],effect='durable writes',source='spec.md:8',
              risk='high',reason='data loss',traits=['retry'],
              stages=[dict(name='parse',source='entry.py:2'),dict(name='flush',source='sink.py:8')])
    doc=flows.compile_map(mapping,[flow])
    state=program(mapping,project=PROJECT,flows=doc,width=8,limit=40)
    while state['jobs']:
        replies=[]
        for job in state['jobs']:
            a=answer(job)
            if job['role']=='trace':
                sub=a['subjects'][0]
                sub.update(target='store',source='entry.py:2')
                if job['intent']=='scenario':
                    sub['checks']=[risk(old_aspect,'a failed flush reports failure')]
                    link=dict(path='E1',id=RULE)
                    if old_aspect:
                        link['aspect']=old_aspect
                    a['results']=[dict(case=c['id'],source='sink.py:8',fault='lost storage',
                        persisted='no batch',observed='success',recovery='retry not requested',
                        counterexample='successful flush',checks=[link]) for c in job['scenarios']]
                elif missing:
                    sub.update(obligations=[TERM],checks=[])
                elif job['intent']=='trace':
                    sub.update(obligations=[TERM],checks=[risk('commit','a failed flush reports failure'),
                               dict(id=RULE,status='PASS',aspect='input',source='entry.py:3')])
                elif job['intent']=='independent':
                    sub.update(conditions or {})
                    sub.update(obligations=[TERM], checks=[risk('commit-retry','repeat with full storage returns error',**changes)])
                else:
                    a['subjects']=[]
            if job['role']=='verify':
                for v,claim in zip(a['verdicts'],job['claims']):
                    v['source']=claim['source']
                    if claim.get('challenge'):
                        v.update(counterexample='normal flush succeeds', quality=dict(supported=True,
                            minimal=True,priority=True,testable=True,rule=True))
                    if claim.get('aspect')=='commit-retry' and verdict != 'confirmed':
                        v.update(decision=verdict)
                        if verdict=='unknown':
                            del v['quality'],v['counterexample']
                        else:
                            v['quality']['supported']=False
            replies.append(a)
        state=program(state,replies)
    if missing:
        return state
    sheet=program(state,conflicts=True)
    ids={c['aspect']:c['key'] for c in sheet['checks']}
    groups=[group([ids['input']],'invalid input')]
    if split:
        groups.extend([group([ids['commit']],'first write'),group([ids['commit-retry']],'retry')])
    else:
        groups.append(group([ids['commit'],ids['commit-retry']],'storage failure'))
    return program(state,bind=dict(snapshot=sheet['snapshot'],groups=groups))

def run(state, **options):
    return revise.run(state, state['plan']['audit']['revision'],state['plan'],PROJECT,**options)


def prepare(state):
    old = program(state,report=True)['checks'][0]
    preview = run(state,coverage=old['key'])
    edit = preview['edit']
    edit.update(editor='editor', authors={k:'writer-'+k for k in edit['authors']},
                verifiers={k:'judge-'+k for k in edit['verifiers']})
    job, = run(state,edits=[edit])['jobs']
    links = [dict(key=r['key'],decision='confirmed',aspect=r.get('aspect'),
                  relation='same' if r.get('aspect') == old.get('aspect') else 'refines',
                  source='sink.py:8 and spec.md:9',coverage='Flush outcome visible for '+r['aspect'])
             for r in job['claims']]
    for link in links:
        link['originalAspect'] = old.get('aspect')
        if link['relation']=='refines':
            link['refinement']='Same flush and failure return on '+link['aspect']
    proof = dict(key=old['key'],token=job['token'],reviewer='independent',independent=True,
                 decision='confirmed',source='sink.py:8 and spec.md:9',links=links,
                 coverage='Every attempt propagates the failed flush before acknowledgement',
                 counterexample='The parser rejects malformed input before opening storage')
    return edit,job,proof


def export(state, edit, proof):
    return run(state,edits=[edit],reviews=[proof],export=True)


class ScenarioCoverage(unittest.TestCase):
    def test_scenario_refs_partition_and_card(self):
        state = sample()
        saved = deepcopy(state)
        before = program(state,report=True)
        old, first, neighbor, second = before['checks']
        self.assertNotIn('independentReview',old)
        self.assertEqual(neighbor['status'],'PASS')
        self.assertFalse(backlog.build(before, PROJECT)['items'])
        edit,job,proof = prepare(state)
        self.assertEqual(edit['replacements'],[first['key'],second['key']])
        self.assertEqual(job['original']['key'],old['key'])
        self.assertEqual(len(job['scenarios']),2)
        self.assertEqual([c['guarantee'] for c in job['claims']],[first['guarantee'],second['guarantee']])
        self.assertFalse(backlog.build(run(state,edits=[edit],export=True),PROJECT)['items'])
        report = export(state,edit,proof)
        self.assertEqual(report,export(json.loads(json.dumps(state)),edit,proof))
        self.assertEqual(saved,state)
        self.assertEqual(program(state,report=True),before)
        self.assertEqual(neighbor,report['checks'][1])
        self.assertEqual(report['guarantees'],before['guarantees'])
        self.assertEqual(report['amendments']['records'][0]['suspended'],old)
        for case in report['scenarioCoverage']['results']:
            self.assertEqual(case['originalRefs'],[old['key']])
            self.assertEqual(case['refs'],edit['replacements'])
            self.assertEqual(case['status'],'FAIL')
        board=backlog.build(report,PROJECT)
        item,=board['items']
        self.assertTrue(item['readyForHandoff'])
        self.assertIsNone(item['decision'])
        self.assertEqual([r['acceptance'] for r in item['evidence']],[c['acceptance'] for c in job['claims']])
        choice,=roadmap.assignment(board)['choices']
        self.assertEqual(choice['purpose'],'propose')
        self.assertEqual(len(choice['findings']),2)
        notes=dict(format=brief.NOTES,lang='en',revision=report['revision'],scope='store',
                   limits='synthetic',tldr='Observe failed writes',keep=[],risks=[],first='Read the spec',
                   areas={'DEV':'check flush'},gaps=[],tasks=[],roadmap=dict(next=[],later=[]))
        data=brief.build(notes,report,PROJECT)
        self.assertEqual(data['backlog'],board)
        self.assertEqual({c['backlogKey'] for c in data['causes']},{item['key']})
        for view in (audit_view.render(report),backlog.markdown(board),backlog.html(board)):
            for link in proof['links']:
                self.assertIn(link['coverage'],view)
        from test_backlog import decision
        previous = decision(item['key'], scope='a'*64, status='accepted')
        stale, = backlog.build(report,dict(PROJECT,decisions=[previous]))['items']
        self.assertEqual(stale['lane'],'review')
        self.assertEqual(stale['decision']['status'],'accepted')

    def test_separate_guarantees_still_need_their_own_merge_review(self):
        state = sample(split=True,old_aspect=None)
        edit,job,proof = prepare(state)
        self.assertNotIn('aspect',job['original'])
        self.assertEqual(len(job['claims']),2)
        report = export(state,edit,proof)
        board = backlog.build(report,PROJECT)
        self.assertEqual(len(board['items']),2)
        self.assertFalse(any(i['readyForHandoff'] for i in board['items']))
        group, = board['handoffReviews']
        merge = confirmed(group)
        merge.update(reason='One flush result guard before acknowledging either attempt')
        merge['confirmation'].update(source='sink.py:8',counterexample='Invalid input never reaches flush')
        merged = backlog.build(report,dict(PROJECT,merges=[merge]))
        item, = merged['items']
        self.assertTrue(item['readyForHandoff'])
        self.assertEqual(item['lane'],'proposed')
        self.assertEqual(len(item['evidence']),2)
        self.assertEqual(len(roadmap.assignment(merged)['choices']),1)
        self.assertEqual(merged,backlog.build(report,dict(PROJECT,merges=[merge])))

    def test_whole_set_and_independent_verdict_required(self):
        state = sample()
        edit,job,proof = prepare(state)
        one,two = edit['replacements']
        neighbor = program(state,report=True)['checks'][2]['key']
        with self.assertRaises(ValueError):
            run(state,edits=[dict(key=edit['key'],editor='writer',replacement=one,token=edit['token'])])
        for change in (dict(replacements=[one]),dict(replacements=[one,neighbor]),
                       dict(replacements=[two,two]),dict(authors={}),dict(verifiers={}),
                       dict(verifiers=edit['authors']),dict(editor='substitute'),dict(token='stale')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                export(state,dict(edit,**change),proof)
        for reviewer in ('ＥDITOR',*edit['authors'].values(),*edit['verifiers'].values()):
            with self.assertRaises(ValueError):
                export(state,edit,dict(proof,reviewer=reviewer))
        a,b = proof['links']
        for links in ([a],[b,b],[b,dict(a,key=neighbor)],[a,dict(b,decision='unknown')],
                      [a,dict(b,aspect=a['aspect'])],[a,dict(b,originalAspect=None)],
                      [a,dict(b,relation='same')],[a,dict(b,refinement='')],[a,dict(b,coverage='')]):
            with self.subTest(links=links), self.assertRaises(ValueError):
                export(state,edit,dict(proof,links=links))
        for change in (dict(token='expired'),dict(independent=False),dict(coverage=''),dict(counterexample='')):
            with self.assertRaises(ValueError):
                export(state,edit,dict(proof,**change))
        for decision in ('unknown','disputed'):
            result = export(state,edit,dict(proof,decision=decision))
            self.assertFalse(backlog.build(result,PROJECT)['items'])
            self.assertIn(decision,audit_view.render(result))
            self.assertEqual(result['checks'][1]['heldBy'],edit['key'])
        with self.assertRaises(ValueError):
            export(sample(split=True),edit,proof)

    def test_changed_inputs_effect_action_and_objections_keep_hold(self):
        edit,_,proof = prepare(sample())
        for change in (dict(conditions=dict(facts={'fallible':True,'queue':True})),
                       dict(verdict='unknown'),dict(verdict='disputed'),
                       dict(consequence='another effect'),dict(fix='change storage layer')):
            with self.subTest(change=change):
                state = sample(**change)
                preview = run(state,coverage=edit['key'])
                self.assertTrue(preview['blockers'])
                self.assertNotIn('edit',preview)
                with self.assertRaises(ValueError):
                    export(state,dict(edit,token=state['seal']),proof)
                self.assertFalse(any(i['readyForHandoff'] for i in
                                     backlog.build(program(state,report=True),PROJECT)['items']))

    def test_missing_bound_finding_has_executable_follow_up(self):
        from test_obligation_revision import finish
        state = sample(missing=True)
        key = program(state,report=True)['checks'][0]['key']
        self.assertIn('--revisit-obligation '+key,run(state,coverage=key)['blockers'][0])
        active = program(state,obligation_keys=[key],expected_revision=state['plan']['audit']['revision'],
                         expected_map=state['plan'],project=PROJECT)
        job, = active['jobs']
        self.assertEqual(job['focus'][0]['flow']['id'],'ingest')
        reply = answer(job)
        reply['subjects'][0].update(target='store',source='entry.py:2',
                                    checks=[risk('commit','a failed flush reports failure')])
        state = finish(program(active,[reply]))
        edit,_,proof = prepare(state)
        report = export(state,edit,proof)
        self.assertEqual(len(report['scenarioCoverage']['results']),2)
        self.assertTrue(backlog.build(report,PROJECT)['items'][0]['readyForHandoff'])
