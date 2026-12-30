"""A disputed input on one calibration path must not prescribe a change."""
from copy import deepcopy
import unittest

import audit_view
import brief
from program import program
from test_audit import practice
from test_review_status import linked
from test_waves import plan


def calibration(history=False, first=True, second=False):
    spec = plan(2)
    spec['audit']['operations'].pop()
    op, = spec['audit']['operations']
    op.update(entries=['E1', 'E2'], paths=['E1', 'E2'], component='meter', operation='calibrate')
    if history:
        op['obligations'] = [dict(id='TST-005', promise='Retain a sample for each correction',
                                  source='manual.md:14')]
    state = program(spec, mode='exhaustive', critical=['E1'], width=8, limit=12)
    state = program(state, [practice(job) for job in state['jobs']])
    replies = []
    for job, value, name in zip(state['jobs'], (first, second), ('north', 'south')):
        subject = dict(scope='operation', target='calibration', source=name+'.md:4',
                       paths=[p['key'] for p in job['paths']],
                       facts=dict(team=False, shared=False, critical=False if history else value),
                       checks=[dict(id='TST-001', status='PASS', source='procedure.md:9')])
        if history:
            subject.update(events=['bug.fixed'] if value else [], complete=value is False,
                           eventSource=name+'.log:7')
        replies.append(dict(token=job['token'], subjects=[subject]))
    return program(state, replies, pause=True)


class GapDisputes(unittest.TestCase):
    def test_conflicting_inputs_keep_the_gap_and_identify_the_next_check(self):
        for history, rule, key, address in [(False, 'TST-002', 'critical', '.md:4'),
                                            (True, 'TST-005', 'bug.fixed', '.log:7')]:
            report = program(calibration(history), report=True)
            original = deepcopy(report)
            self.assertEqual(report['unattempted'][0]['id'], rule)
            data = linked(report, None)
            for lang, title, disputed, action in [
                    ('ru', 'Без попытки · пример', 'Применимость спорна', 'Сверьте'),
                    ('en', 'Not attempted · example', 'Applicability disputed', 'Compare')]:
                data['lang'] = lang
                pages = [brief.markdown(data).split('## program')[0], brief.html(data).split('<pre>')[0]]
                if lang == 'ru':
                    pages.append(audit_view.render(report))
                for page in pages:
                    with self.subTest(history=history, lang=lang, view=page[:25]):
                        line = page.split(title, 1)[1].split('</p>')[0].splitlines()[0]
                        for word in ('E1', rule, disputed, action, key, 'north'+address, 'south'+address):
                            self.assertIn(word, line)
                        self.assertNotIn('MUST', line)
                        self.assertNotIn('Закрепи', line)
                        if history:
                            self.assertIn('manual.md:14', page)
                            self.assertIn('Retain a sample', page)
            items = audit_view.coverage(report).split('<code>'+rule+'</code>')[1].split('</ul>')[0]
            first, second = [part.split('</li>')[0] for part in items.split('<li>')[1:]]
            self.assertIn('Применимость спорна', first)
            self.assertNotIn('MUST', first)
            self.assertIn('E2', second)
            self.assertIn('MUST', second)
            self.assertNotIn('спорна', second)
            independent = audit_view.coverage(report).split('<code>SEC-001</code>')[1].split('</li>')[0]
            self.assertIn('MUST · Операция · ', independent)
            self.assertIn('E1', independent)
            self.assertNotIn('спорна', independent)
            paths = [value for key, value in dict(brief.sections(data))['Program coverage']
                     if key.startswith(('E1 ·', 'E2 ·'))]
            self.assertIn('Applicability disputed', paths[0])
            self.assertNotIn('Applicability disputed', paths[1])
            if history:
                data['lang'] = 'en'
                rows = dict(brief.sections(data))['Program coverage']
                terms = [detail for name, detail in rows if name == rule]
                self.assertIn('Applicability disputed', terms[0])
                self.assertNotIn('MUST', terms[0])
                self.assertIn('For this object MUST', terms[1])
            self.assertEqual(report, original)

    def test_missing_or_agreeing_second_source_is_not_a_dispute(self):
        for history, rule in [(False, 'TST-002'), (True, 'TST-005')]:
            for second in (True, None):
                report = program(calibration(history, True, second), report=True)
                cell, = [obj['checks'][rule] for obj in report['expected']['objects'] if obj['paths'] == ['E1']]
                self.assertEqual((cell['level'], cell['status']), ('unknown', 'SKIPPED'))
                data = linked(report, None)
                data['lang'] = 'en'
                line = brief.markdown(data).split('Not attempted · example')[1].splitlines()[0]
                self.assertIn(rule + (' · Catalog SHOULD · For this object MUST' if history else ' · MUST'), line)
                self.assertNotIn('disputed', line)
            excluded = program(calibration(history, False, False), report=True)
            self.assertNotIn(rule, [gap['id'] for gap in excluded['gaps']])
