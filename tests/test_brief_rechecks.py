"""One repaired cause can have two entries, a coverage gap and an unrelated release hold."""
from copy import deepcopy
from html import escape
import unittest

import backlog
import brief
import drift
from discovery import fingerprint
from program import program
from test_contract_path import action, verify
from test_handoff import confirmed
from test_program import answer
from test_waves import plan


PROJECT = dict(id='reader')


def export(rev, skip=False):
    data = plan(2)
    data['audit']['revision'] = data['inventory']['revision'] = rev * 40
    data['inventoryDigest'] = fingerprint(data['inventory'])
    state = program(data, width=8, project=PROJECT)
    while state['jobs']:
        replies = []
        for job in state['jobs']:
            reply = verify(job) if job['role'] == 'verify' else answer(job)
            if job['role'] == 'trace':
                subject, = reply['subjects']
                reply['subjects'] = []
                if job['intent'] == 'trace':
                    for path in subject['paths']:
                        if skip and path == 'E2':
                            continue
                        check = (dict(action(), acceptance='Report errors on ' + path) if rev in ('a', 'd')
                                 else subject['checks'][0])
                        reply['subjects'].append(dict(subject, target='Read ' + path, paths=[path], checks=[check]))
            replies.append(reply)
        state = program(state, replies)
    return program(state, report=True)


def notes(report, lang='en'):
    return dict(format=brief.NOTES, lang=lang, revision=report['revision'], scope='reader',
                tldr='Review error handling', keep=['Accept valid input'], risks=[], tasks=[],
                limits='Dependency failure on A (ci-a.log:4) and C (ci-c.log:7). Deployment unverified.',
                first='Resolve the CI failure', areas={'DEV': 'Reader'}, gaps=['Request deployment record'],
                roadmap=dict(next=[], later=[dict(action='Scale out', reason='Low traffic',
                                                 source='load:8', trigger='Queue depth above 100')]))


class BriefRechecks(unittest.TestCase):
    def test_two_entries_one_task_across_gap(self):
        before, partial, after = export('a'), export('b', skip=True), export('c')
        self.assertEqual(drift.build(partial, PROJECT, before)['counts'], dict(now_passing=1, not_checked=1))
        self.assertEqual(drift.build(after, PROJECT, before)['counts'], dict(now_passing=2))
        group, = backlog.build(before, PROJECT)['handoffReviews']
        previous = backlog.build(before, dict(PROJECT, merges=[confirmed(group)]))
        item, = previous['items']
        checks = [dict(backlogKey=e['backlogKey'], acceptance=e['acceptance'], result='PASS',
                       source='checks.log:' + e['paths'][0][1], observed='Rejected <bad> on ' + e['target'])
                  for e in item['evidence']]
        one = [check for check in checks if 'E1' in check['acceptance']]
        proof = dict(key=item['key'], content=item['content'], revision=partial['revision'], checks=one)
        with self.assertRaisesRegex(ValueError, 'missing=1'):
            brief.build(notes(partial), partial, dict(PROJECT, rechecks=[proof]), previous)
        gap = brief.build(notes(partial), partial, PROJECT, previous)
        self.assertFalse(gap['backlog']['comparison']['fixed'])
        self.assertIn('Absent without acceptance 1', brief.markdown(gap).split('## ', 2)[1])
        self.assertIn('Report errors on E2', brief.html(gap).split('id="rechecks">')[1].split('</section>')[0])
        unproven = brief.build(notes(after), after, PROJECT, gap['backlog'])
        self.assertIn('Passed acceptance 0', brief.html(unproven).split('</section>')[0])
        config = dict(PROJECT, rechecks=[dict(proof, revision=after['revision'], checks=checks)])
        for lang, count, warning in [('en', 'Passed acceptance 1', 'Check release readiness separately'),
                                     ('ru', 'Прошли приёмку 1', 'Готовность к выпуску проверьте отдельно')]:
            data = brief.build(notes(after, lang), after, config, gap['backlog'])
            saved = deepcopy(data)
            self.assertEqual(data['backlog']['comparison']['fixed'], config['rechecks'])
            html, md = brief.html(data), brief.markdown(data)
            self.assertEqual(data, saved)
            self.assertIn('href="#rechecks"', html.split('</section>')[0])
            for top in (html.split('</section>')[0], md.split('## ', 2)[1]):
                for part in (count, warning, data['limits'], data['first'], data['keep'][0], 'Queue depth above 100'):
                    self.assertIn(part, top)
                self.assertNotIn('checks.log', top)
            details = html.split('id="rechecks">')[1].split('</section>')[0]
            for part in (before['revision'], after['revision'], item['title'], *[c['source'] for c in checks],
                         *[c['observed'] for c in checks], *[c['acceptance'] for c in checks]):
                self.assertIn(escape(part), details)
                self.assertIn(part, md.split('## program')[0])
            self.assertNotIn('<bad>', details)
        # Evidence from the environment changes the notes only. CI is still a separate constraint.
        deployed = dict(notes(after), gaps=[], limits='Dependency failure on A and C. Deployment verified on '
                        + after['revision'] + ' (stage.log:8).')
        updated = brief.build(deployed, after, config, gap['backlog'])
        self.assertEqual(updated['backlog'], data['backlog'])
        top = brief.html(updated).split('</section>')[0]
        for part in (deployed['limits'], 'Passed acceptance 1', 'Check release readiness separately'):
            self.assertIn(part, top)
        again = export('d')
        group, = backlog.build(again, PROJECT)['handoffReviews']
        returned = brief.build(notes(again), again, dict(PROJECT, merges=[confirmed(group)]), updated['backlog'])
        self.assertIn('Returned 1', brief.markdown(returned).split('## ', 2)[1])
        self.assertIn(after['revision'] + ' → ' + again['revision'], brief.html(returned))

    def test_long_keep_list_starts_with_two_examples_and_preserves_the_rest(self):
        report = export('c')
        keep = ['Valid input', 'Error status', 'No repeat <write>']
        data = brief.build(dict(notes(report), keep=keep), report, PROJECT)
        summary = brief.html(data).split('</section>')[0]
        initial, details = summary.split('id="more-keep"')
        self.assertIn(keep[1], initial)
        self.assertIn(escape(keep[-1]), details)
        self.assertNotIn('href="#rechecks"', summary)
