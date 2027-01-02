"""DEL-002 selects a release check. Reviewers supply the evidence decisions."""
import unittest

import praxislint as pl
from test_drift import check, compare, export
from test_guidance import fact, plan


class DeliveryOperation(unittest.TestCase):
    def test_release_window_and_deployment_are_independent(self):
        release = ['release.published']
        for events, complete, deploy, prod, expected in [
            (release, True, True, True, 'must'),
            (release, True, True, False, 'should'),
            (release, True, False, True, 'na'),
            (release, True, None, True, 'unknown'),
            (['deploy.changed'], True, True, True, 'na'),
            ([], False, True, True, 'unknown'),
        ]:
            with self.subTest(events=events, complete=complete, deploy=deploy, prod=prod):
                facts = [fact('prod', prod, 'target')]
                if deploy is not None:
                    facts.append(fact('deploy', deploy, 'manifest'))
                data = plan(events=events, complete=complete, eventSource='history', facts=facts)
                row, = pl.explain('DEL-002', data)['operations']
                self.assertEqual(row['decision']['level'], expected)

    def test_published_instructions_and_counterexamples(self):
        card = pl.explain('DEL-002')
        rule = card['rule']
        self.assertEqual(rule['events'], 'release.published')
        self.assertEqual(rule['scopes'], ['change', 'deployment', 'operation'])
        self.assertIn(rule['check'], pl.mapping('mapping.tsv')['DEL-002'][1])
        for phrase in ('новой версией', 'Если договор', 'до и после', 'той же поставки',
                       'контрольный отказ', 'остановки выпуска'):
            self.assertIn(phrase, rule['check'])
        self.assertIn('старой реплики', rule['focus'])
        self.assertIn('общей пробы', card['examples']['gap'])
        self.assertIn('Разовая выгрузка', card['examples']['alternative'])
        self.assertIn('какая из двух версий', card['examples']['missing'])

    def test_recheck_preserves_gaps_and_distinguishes_the_process_probe(self):
        for target, aspect in [('receipt', 'append before issue across replacement'),
                               ('worker', 'result via Q within 60s across replacement')]:
            def observation(status, evidence, condition=aspect):
                return check(status, id='DEL-002', scope='operation', target=target,
                             level='must', aspect=condition, source=evidence)

            old = export('old', observation('FAIL', 'release.log:1'))
            for status, evidence, transition in [
                ('UNKNOWN', 'unknown-replica:2', 'unknown'),
                ('PARTIAL', 'before-replacement-only:3', 'partial'),
                ('FAIL', 'check-missed-negative-control:4', 'still_failing'),
                ('PASS', 'paired-results-and-control:5', 'now_passing'),
            ]:
                with self.subTest(target=target, evidence=evidence):
                    result = compare(old, observation(status, evidence))
                    self.assertEqual(result['counts'], {transition: 1})
            probe = observation('PASS', 'health:6', 'process alive')
            self.assertEqual(compare(old, probe)['counts'], {'not_checked': 1, 'new': 1})
