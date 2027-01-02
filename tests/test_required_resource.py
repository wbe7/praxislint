"""DEL-001 selects a delivery review. Resource verdicts require separate evidence."""
import unittest

import praxislint as pl


class RequiredResource(unittest.TestCase):
    def test_delivery_scope_and_event_window(self):
        for deployed, events, complete, expected in (
            (True, ['deploy.changed'], True, 'must'),
            (True, ['ci.changed'], True, 'must'),
            (True, ['release.published'], True, 'must'),
            (False, ['deploy.changed'], True, 'na'),
            (None, ['deploy.changed'], True, 'unknown'),
            (True, [], False, 'unknown'),
            (True, [], True, 'na'),
        ):
            with self.subTest(deployed=deployed, events=events, complete=complete):
                facts = [] if deployed is None else [
                    dict(key='deploy', value=deployed, source='delivery record')]
                operations = [
                    dict(component=component, operation=action, paths=[path],
                         facts=facts, events=events, complete=complete, eventSource='diff')
                    for component, action, path in (
                        ('receipt', 'append', 'journal'),
                        ('worker', 'receive', 'queue'))
                ]
                plan = dict(mode='diff', base='prior', revision='sample', window='release',
                            operations=operations)
                card = pl.explain('DEL-001', plan)
                self.assertEqual(list(card['facts']), ['deploy'])
                self.assertEqual(len(card['operations']), 2)
                for operation in card['operations']:
                    decision = operation['decision']
                    self.assertEqual(decision['level'], expected)
                    self.assertNotIn('status', decision)

    def test_explain_distinguishes_omission_alternative_and_missing_evidence(self):
        card = pl.explain('DEL-001')
        examples = card['examples']
        self.assertIn('профиль не выбран', examples['gap'])
        self.assertIn('нет компонента журнала', examples['gap'])
        self.assertIn('разрешённая роль', examples['alternative'])
        self.assertIn('право получать сообщения', examples['alternative'])
        self.assertIn('UID:GID', examples['missing'])
        self.assertIn('ACL', examples['missing'])
        self.assertIn('неизвестно', examples['missing'])
        self.assertIn('поставки в среду нет', examples['outside'])
