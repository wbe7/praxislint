"""Synthetic evidence for a conversion client and an independently deployed receiver."""
from copy import deepcopy
import unittest

import audit_view
import brief
from discovery import fingerprint
from program import program
from test_audit import practice
from test_review_status import linked
from test_waves import plan


TERM = dict(id='DEV-007', promise='Emit mass in grams', source='exchange.md:4')


def conversion(mode='full'):
    spec = plan(4)
    roles = [('scale', 'send'), ('scale', 'preview'), ('store', 'accept'), ('scale', 'list')]
    for i, (entry, op, (role, name)) in enumerate(zip(
            spec['inventory']['entries'], spec['audit']['operations'], roles), 1):
        entry.update(label=name, source=f'{role}.py:{i}', surface='http' if role=='store' else 'command')
        op.update(component=role, operation=name)
    spec['inventoryDigest'] = fingerprint(spec['inventory'])
    spec['targets'] = {'change':['v2', 'v1', 'v3']}
    state = program(spec, mode=mode, width=8, limit=12)
    windows = []
    for name, events, complete, status in [('v2', [], False, 'UNKNOWN'), ('v1', [], True, 'N/A'),
                                           ('v3', ['api.breaking'], False, 'PARTIAL')]:
        check = dict(id='API-002', status=status, source=name+'.md:3')
        if not complete:
            check['nextCheck'] = 'Compare client support with '+name+' release records'
        windows.append(dict(scope='change', target=name, source=name+'.md:2', events=events,
                            complete=complete, eventSource=name+'.log:1-7', facts={}, checks=[check]))
    client = dict(scope='component', target='scale', source='exchange.md:5', facts={'api':True},
                  checks=[dict(id='API-008', status='UNKNOWN', source='matrix.md:2',
                               nextCheck='Obtain results for the supported reader')])
    state = program(state, [practice(j, client, *windows) if 'API' in j['areas'] else practice(j)
                            for j in state['jobs']])
    job, = state['jobs']
    subjects = []
    for path in job['paths']:
        name = path['operation']
        facts = dict(api=name in ('send','accept'), lib=False, messages=False)
        checks = [dict(id='API-001', status='PASS' if facts['api'] else 'N/A',
                       source='exchange.md:2' if facts['api'] else 'scale.py:7 · internal use only')]
        if name != 'accept':
            facts.update(cli=True, machineout=name!='preview')
            checks.append(dict(id='DEV-007', status='N/A' if name=='preview' else 'PASS',
                               source='format.py:2 · '+name))
        else:
            facts.update(queue=True, effect=True)
            checks.append(dict(id='REL-006', status='PARTIAL', source='store.py:6',
                               nextCheck='Check recovery after commit and before receipt'))
        subjects.append(dict(scope='operation', target=name, paths=[path['key']], source=path['source'],
                             facts=facts, checks=checks, obligations=[TERM] if name=='send' else []))
    state = program(state, [dict(token=job['token'], subjects=subjects)])
    return program(state, report=True)


class PracticeScope(unittest.TestCase):
    def test_client_receipt_and_private_output_are_distinct(self):
        report = conversion()
        rows = {(r['target'], r['id']): r for r in report['checks']}
        self.assertEqual(len(report['areas']), 17)
        self.assertEqual(report['completion'], 'INCOMPLETE')
        self.assertEqual([rows[target, 'API-001']['level'] for target in ('send', 'accept', 'preview')],
                         ['must', 'must', 'na'])
        self.assertEqual(rows['scale', 'API-008']['status'], 'UNKNOWN')
        self.assertEqual(rows['accept', 'REL-006']['status'], 'PARTIAL')
        self.assertEqual([rows[t, 'DEV-007']['level'] for t in ('send', 'list', 'preview')],
                         ['must', 'should', 'na'])
        self.assertNotIn('obligation', rows['list', 'DEV-007'])
        self.assertEqual(rows['send', 'DEV-007']['catalogDecision']['level'], 'should')
        self.assertEqual([(rows[v, 'API-002']['level'], rows[v, 'API-002']['status'])
                          for v in ('v1', 'v2', 'v3')], [('na', 'N/A'), ('unknown', 'UNKNOWN'), ('must', 'PARTIAL')])

    def test_reading_views_explain_evidence_without_changing_coverage(self):
        for mode in ('full', 'exhaustive'):
            report = conversion(mode)
            original = deepcopy(report)
            data = linked(report, None)
            for lang, words in [('ru', ('Каталог SHOULD', 'Для объекта MUST', 'Неполное окно', 'Полное окно',
                                        'Возможный уровень MUST', 'Без попытки')),
                                ('en', ('Catalog SHOULD', 'For this object MUST', 'Partial window', 'Complete window',
                                        'Possible level MUST', 'Not attempted'))]:
                data['lang'] = lang
                views = [brief.markdown(data).split('## program')[0], brief.html(data).split('<pre>')[0]]
                if lang == 'ru':
                    views.append(audit_view.render(report))
                for view in views:
                    for token in (*words, 'scale · send', 'store · accept', 'store.py:3', 'exchange.md:4',
                                  'Emit mass in grams', 'v2.log:1-7', 'api.breaking', 'v1.log:1-7',
                                  'Obtain results for the supported reader', 'Check recovery after commit'):
                        self.assertTrue(token in view, (mode, lang, token))
            self.assertEqual(report, original)

    def test_known_contract_possible_ceiling_and_unrelated_history(self):
        from assessment import run
        from test_guidance import fact

        def check(events, complete, **facts):
            operation = dict(component='reader', operation='read', paths=['input'],
                             facts=[fact(k, v, 'release.md:2') for k, v in facts.items()],
                             events=events, complete=complete, eventSource='session.log:1-6')
            data = dict(revision='v1', mode='audit', kinds=['product', 'agent'], window='one session',
                        operations=[operation])
            return run(data)['operations'][0]

        partial = check(['agent.run'], False, lib=True, messages=False, agents=True)
        interface = partial['selected']['API-001']
        self.assertEqual((interface['level'], interface['ceiling']), ('should', 'must'))
        self.assertIn('AGT-008', partial['uncertain'])
        self.assertIn('AGT-008', check(['agent.run'], True, agents=True)['excluded'])
        self.assertEqual(check(['agent.delegate'], False, agents=True)['selected']['AGT-008']['level'], 'must')
        self.assertIn('API-001', check([], False)['uncertain'])

    def test_missing_baseline_is_not_recomputed_and_sources_are_escaped(self):
        report = conversion()
        row, = [r for r in report['checks'] if r.get('obligation')]
        del row['catalogDecision']
        row['profile']['entries'][0]['source'] = '<untrusted>'
        data = linked(report, None)
        data['lang'] = 'en'
        for page in (brief.html(data), audit_view.render(report)):
            self.assertIn('&lt;untrusted&gt;', page)
            self.assertNotIn('<untrusted>', page)
        self.assertIn('Catalog unavailable', brief.markdown(data))
        self.assertIn('Каталог не указан', audit_view.render(report))

    def test_suspended_observation_keeps_previous_scope_and_action(self):
        from test_late_causes import PROJECT, action, late, waiting
        report = late(waiting(action()))
        data = linked(report, PROJECT)
        data['lang'] = 'en'
        for page in (brief.markdown(data).split('## program')[0], brief.html(data).split('<pre>')[0]):
            self.assertIn('Earlier result FAIL', page)
            self.assertIn('Reject invalid records', page)
            self.assertIn('terms.md:8', page)
            self.assertIn('Catalog MUST', page)
        self.assertEqual(report['checks'][0]['status'], 'UNKNOWN')
