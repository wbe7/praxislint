"""SEC-001 is reviewer guidance. No secret inspection or automatic classification."""
import unittest

import bundle
import praxislint


class SecretEvidence(unittest.TestCase):
    def test_examples_distinguish_evidence_from_applicability(self):
        rules = praxislint.load()[2]
        rule = next(r for r in praxislint.select({}, kind='product') if r['id'] == 'SEC-001')
        self.assertEqual(rule['level'], 'must')
        cases = praxislint.guidance(rules)['SEC-001']
        self.assertIn('подтвердил раскрытие', cases['gap'])
        self.assertIn('подтвердил заглушку', cases['alternative'])
        self.assertIn('только к этому примеру', cases['alternative'])
        self.assertIn('UNKNOWN', cases['missing'])
        self.assertIn('без значений', cases['missing'])

    def test_both_skills_ship_safe_check_and_mapping(self):
        files = dict(bundle.files())
        rule = next(r for r in praxislint.load()[2] if r['id'] == 'SEC-001')
        check = rule['check']
        for term in ('заранее очищенным', 'синтетические данные', 'подтверждение владельца',
                     'без значений', 'Не проверяй ключи', 'UNKNOWN'):
            self.assertIn(term, check)
        for skill in (bundle.INIT, bundle.REVIEW):
            with self.subTest(skill=skill):
                ref = skill + '/references/'
                section = files[ref + 'SEC.md'].decode().split('SEC-001', 1)[1].split('SEC-002', 1)[0]
                self.assertIn(check, section)
                self.assertNotIn('Различай заглушки и рабочие значения', section)
                mapping = files[ref + 'mapping.tsv'].decode().splitlines()
                row, = [line for line in mapping if line.startswith('SEC-001\tSEC-001\t')]
                self.assertIn(check, row)
                policy = files[ref + 'policy.md'].decode().split('## SEC-001', 1)[1].split('\n## ', 1)[0]
                for term in ('до чтения', 'без значений', 'Не проверяй ключи', 'before reading',
                             'synthetic data', 'without values', 'Never test keys'):
                    self.assertIn(term, policy)
                self.assertGreaterEqual(policy.count('UNKNOWN'), 2)
