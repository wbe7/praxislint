"""Synthetic decisions, registration identity and unresolved evidence."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import audit_view
import backlog
import brief
import discovery
from program import program
import review_status
import roadmap
from test_backlog import project
from test_backlog_p4 import reviewed, run
from test_handoff import open_check
from test_object_continuity import sampled
from test_projected_conflict import trace, PROJECT
from test_waves import plan


def linked(report, config):
    notes = json.loads((brief.pl.ROOT/'examples/brief.json').read_text(encoding='utf8'))
    notes.update(revision=report['revision'], tasks=[])
    return brief.build(notes, report, config)


class ReviewStatus(unittest.TestCase):
    def mapped(self, source):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        def git(*args):
            return subprocess.check_output(['git','-C',root,*args],text=True).strip()
        git('init','-q')
        (root/'routes.go').write_text(source,encoding='utf8')
        git('add','routes.go')
        git('-c','user.name=test','-c','user.email=t@example.org','commit','-qm','sample')
        return root, discovery.discover(root,git('rev-parse','HEAD'),registrations=True)

    def test_group_suffix_redaction_alias_and_flat_control(self):
        root,m = self.mapped('''root.GET("/items", list)
v1 := root.Group("/secret")
v1.GET("/items", list)
admin := v1.Group("/admin")
admin.GET("/items", list)
other := root.Group(prefix)
other.GET("/items", list)
alias := other
alias.GET("/items", list)
// plain := root.Group("/ignored")
plain.GET("/items", list)
root.GET("/v1/items", list)
''')
        entries = m['inventory']['entries']
        self.assertEqual([e['id'] for e in entries], ['E'+str(i) for i in range(1,8)])
        self.assertEqual([e['source'] for e in entries], ['routes.go:'+str(i) for i in (1,3,5,7,9,11,12)])
        self.assertEqual([e['label'] for e in entries], ['GET /items']*6+['GET /v1/items'])
        self.assertEqual([e['id'] for e in entries if e.get('routeScope')], ['E2','E3','E4','E5'])
        self.assertNotIn('/secret', json.dumps(m))
        self.assertNotIn('ambiguousEntries', program(m,mode='exhaustive',repo=root,estimate=True))

    def test_before_first_assignment_and_linked_views(self):
        root,m = self.mapped('''if flag {
  r.Get("/cart", a)
} else {
  r.Get("/cart", b)
}
cache.Get("/cart", config)
other.Get("/cart", c)
''')
        first, cache, control = m['audit']['operations']
        m['excluded'] = [dict(entries=cache['entries'],source='routes.go:6',reason='not HTTP')]
        m['audit']['operations'] = [first,control]
        for op in (first,control):
            op.update(source='routes.go:2',risk='low',effect='read',reason='query')
        opts = dict(mode='exhaustive',repo=root,project=project())
        preview = program(m,estimate=True,**opts)
        # Excluded candidates have no known operation. Either active router
        # can be affected by the excluded lookup in the same file.
        self.assertEqual(len(preview['entryConflicts']), 2)
        group, = [g for g in preview['entryConflicts'] if len(g['active']) == 2]
        self.assertEqual([e['id'] for e in group['active']], ['E1','E2'])
        self.assertEqual(group['excluded'], [dict(id='E3',source='routes.go:6')])
        self.assertEqual(len(group['reasons']),2)
        report = program(program(m,**opts), report=True)
        self.assertEqual(report['entryConflicts'], preview['entryConflicts'])
        self.assertIn(group['fingerprint'], report['ambiguousEntries'])
        data = linked(report,project())
        for view in (brief.html(data), brief.markdown(data), audit_view.render(report),
                     backlog.brief(data['backlog']), backlog.html(data['backlog'])):
            self.assertIn('E3 @ routes.go:6',view)
            self.assertIn('Номер строки',view)
            self.assertIn('E2 @ routes.go:4',view)
        first.update(entries=['E1'],paths=['E1'])
        m['excluded'][0]['entries'].append('E2')
        for g in program(m,estimate=True,**opts)['entryConflicts']:
            self.assertEqual(g['reasons'],['excluded-same-label-file'])

    def test_distinct_routers_control(self):
        root, m = self.mapped('a.GET("/cart", x)\nb.GET("/cart", y)\n')
        self.assertEqual(len(m['audit']['operations']), 2)
        self.assertNotIn('entryConflicts', program(m, mode='exhaustive', repo=root, estimate=True))

    def test_previous_collision_stays_a_hold(self):
        before = backlog.build(sampled(True,True),project())
        later = backlog.build(sampled(False,True),project(),before)
        history, = later['entryConflicts']
        self.assertTrue(history['historical'])
        self.assertFalse(history['current'])
        self.assertEqual(history['lastSeen'], before['revision'])
        self.assertEqual(history['active'], before['entryConflicts'][0]['active'])
        self.assertFalse(later['items'][0]['readyForHandoff'])
        self.assertIn('История',backlog.markdown(later))

    def test_blocked_effect_does_not_propose_a_fix(self):
        _, report = trace(dict(acceptance='special case'))
        data = linked(report,PROJECT)
        board = data['backlog']
        self.assertFalse(board['items'])
        self.assertFalse(roadmap.assignment(board)['choices'])
        self.assertFalse(data['tasks'])
        self.assertIn('href="#investigations"',brief.html(data))
        self.assertIn('Карточки с блокировками',brief.html(data))
        self.assertEqual(len(board['investigations']),2)
        effect, = [i for i in board['investigations'] if i['heldBy']]
        self.assertEqual(effect['purpose'], 'investigate')
        self.assertEqual(effect['reviewedPriority'], 'P2')
        self.assertNotIn('reviewedPriority',board['investigations'][1])
        self.assertTrue(all('priority' not in q for q in board['questions']))
        report.pop('reviewedPriorities')
        prior = backlog.build(report,PROJECT)
        self.assertFalse(any('reviewedPriority' in i for i in prior['investigations']))
        self.assertFalse(prior['items'])
        self.assertEqual(board['investigations'][1]['purpose'], 'evidence')
        self.assertFalse(effect['readyForHandoff'])
        self.assertNotIn('fix',effect)
        self.assertNotIn('acceptance',effect)
        self.assertIn(effect['heldBy'],effect['nextCheck'])
        for view in (brief.html(data), brief.markdown(data), audit_view.render(report),
                     backlog.brief(board), backlog.html(board), backlog.markdown(board)):
            self.assertIn(effect['consequence'],view)
            self.assertIn('Расследовать до передачи',view)
            self.assertNotIn('special case',view)

    def test_open_issue_not_a_bug_and_prioritized_hold(self):
        issue = open_check(nextCheck='replay the retry <script>')
        self.assertFalse(run('r',None,issue)['investigations'])
        board = run('r',None,reviewed(priority='P1'),issue,open_check(target='other'))
        item, = board['items']
        self.assertFalse(item['readyForHandoff'])
        self.assertEqual(roadmap.assignment(board)['choices'][0]['purpose'],'verify')
        self.assertIn('questions[0]',str(item['nextChecks']))
        self.assertIn('replay the retry',str(item['nextChecks']))
        self.assertNotIn('questions[1]',str(item['nextChecks']))
        self.assertNotIn('<script>',backlog.html(board))
        control = run('r',None,reviewed(priority='P1'),open_check(target='other'))
        self.assertTrue(control['items'][0]['readyForHandoff'])
        self.assertNotIn('nextChecks',control['items'][0])

    def test_unknown_applicability_and_missing_work_are_independent(self):
        report = program(program(plan(2),mode='exhaustive',limit=0),report=True)
        summary = report['coverageSummary']
        self.assertEqual(summary['started'],0)
        self.assertEqual(summary['decidedPaths'],0)
        self.assertEqual(summary['unstarted'],summary['objectChecks'])
        self.assertEqual(summary['inconclusive'],0)
        self.assertGreater(summary['unknownApplicability'],0)
        self.assertFalse(report['checks'])
        report.pop('coverageSummary')
        data = linked(report,None)
        self.assertEqual(data['coverageSummary'],summary)
        for view in (brief.html(data),brief.markdown(data),audit_view.render(report)):
            self.assertIn('Применимость неизвестна',view)
            self.assertIn('Проверки объектов без попытки',view)
        partial = review_status.coverage(dict(gaps=[], expected=dict(objects=[dict(checks={
            'id':dict(status='PARTIAL',level='must')})])))
        self.assertEqual((partial['unstarted'],partial['inconclusive'],partial['unknownApplicability']),(0,1,0))

    def test_reviewed_failure_with_many_questions_has_one_first_step(self):
        for category, subject in [('risk','dispatcher'), ('defect','inventory')]:
            with self.subTest(category=category):
                row = reviewed(target=subject, priority='P1', category=category,
                               consequence='duplicate <effect>', key='F2.1')
                queries = [open_check(target=subject, nextCheck=f'compare replay {i} <input>')
                           for i in range(12)]
                board = run('r',None,row,*queries,open_check(target='unrelated'))
                item, = board['items']
                case, = board['investigations']
                self.assertEqual((case['itemKey'],case['evidence']), (item['key'],[0]))
                self.assertEqual((case['category'],case['status'],case['reviewedPriority']),
                                 (category,'FAIL','P1'))
                self.assertEqual(case['blockers'],item['handoffBlockers'])
                self.assertEqual(case['nextCheck'],board['questions'][case['firstQuestion']]['nextCheck'])
                self.assertEqual(case['consequence'],row['consequence'])
                self.assertFalse(case['readyForHandoff'] or item['readyForHandoff'])
                self.assertNotIn('fix',case)
                self.assertNotIn('acceptance',case)
                self.assertGreater(len(item['nextChecks']),10)
                page = backlog.html(board)
                self.assertIn('href="#card-0"',page)
                self.assertIn('id="card-0"',page)
                self.assertNotIn('<effect>',page)
                self.assertNotIn('<input>',page)
                self.assertEqual(roadmap.assignment(board)['choices'][0]['purpose'],'verify')
                self.assertFalse(run('r',None,row)['investigations'])

    def test_shared_boundary_does_not_merge_distinct_effects(self):
        a = reviewed(key='F3.1',target='inbox',priority='P1')
        b = reviewed(key='F4.1',target='export',category='defect',consequence='stale snapshot',
                     priority='P1',fix='flush snapshot')
        board = run('r',None,a,b)
        cases = board['investigations']
        self.assertEqual({i['key'] for i in cases},{a['key'],b['key']})
        for case, peer in (cases, cases[::-1]):
            self.assertEqual(case['relatedItems'],[peer['itemKey']])
            self.assertIsNone(case['firstQuestion'])
        self.assertFalse(run('r',None,a,dict(b,rootCause=dict(boundary='other',mechanism='missing flush')))['investigations'])

    def test_counts_distinguish_author_notes_from_linked_owner_decisions(self):
        from test_contract_path import action
        from test_late_causes import pick, reviewed as confirm, waiting, PROJECT as config
        report = program(confirm(waiting(action())), report=True)
        for lang, labels in [('ru',('Предложения из заметок','Карточки бэклога','Приняты владельцем и допущены')),
                             ('en',('Proposals from notes','Backlog cards','Accepted by owner and cleared'))]:
            data = brief.build(dict(pick(report),lang=lang), report, config)
            counts = dict(review_status.proposal_counts(data, lambda ru,en: en if lang=='en' else ru))
            self.assertEqual([counts[k] for k in labels], ['0','1','0'])
            for render in (brief.html,brief.markdown):
                for label in labels:
                    self.assertIn(label,render(data))
