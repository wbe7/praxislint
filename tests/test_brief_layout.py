"""The opening screen links an example to its own evidence without inferring a priority."""
from html import escape
import json
import re
import unittest

import brief
import praxislint as pl
from program import program
from test_contract_path import action
from test_decision_trace import decoder
from test_late_causes import PROJECT, pick, reviewed, waiting


class BriefLayout(unittest.TestCase):
    def example(self, lang):
        return json.loads((pl.ROOT / f'examples/orders/notes.{lang}.json').read_text(encoding='utf8'))

    def summary(self, data):
        page = brief.html(data)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn('<script', page)
        for anchor in set(re.findall(r'href="#([^"]+)"', page)):
            self.assertEqual(page.count(f'id="{anchor}"'), 1, anchor)
        return page.split('<section class="summary"', 1)[1].split('</section>', 1)[0]

    def test_example_is_not_the_authors_choice(self):
        for lang, marker in [('ru', 'Пример предложения'), ('en', 'Proposal example')]:
            with self.subTest(lang=lang):
                notes = self.example(lang)
                # Author still names T1. T2 appears first in the source, independent of priority.
                notes['tasks'].reverse()
                example = notes['tasks'][0]
                example.update(cause='Replay <input>', consequence='Stock & inventory </div><script>')
                top = self.summary(brief.build(notes))
                for text in (marker, notes['first'], notes['scope'], notes['limits'], notes['keep'][0],
                             notes['roadmap']['later'][0]['trigger'], example['cause'],
                             example['consequence'], example['source']):
                    self.assertIn(escape(text), top)
                self.assertIn('href="#task-T2"', top)
                self.assertIn('href="#concerns"', top)
                self.assertNotIn('href="#coverage"', top)
                self.assertEqual('href="#topics"' in top, bool(notes.get('topics')))

    def test_no_proposal_and_no_deferral(self):
        notes = dict(self.example('en'), tasks=[], keep=[], gaps=[], roadmap=dict(next=[], later=[]))
        top = self.summary(brief.build(notes))
        self.assertIn(escape(notes['risks'][0]), top)
        self.assertIn('href="#roadmap"', top)
        self.assertNotIn('Suggested deferral', top)
        self.assertNotIn('href="#task-', top)
        top = self.summary(brief.build(dict(notes, risks=[])))
        self.assertNotIn('class="effect"', top)
        self.assertNotIn('href="#concerns"', top)
        self.assertIn('href="#evidence"', top)

    def test_held_example_keeps_its_status_and_path_to_checks(self):
        notes, report = decoder()
        top = self.summary(brief.build(notes, report, PROJECT))
        example = top.split('<div class="effect">')[1].split('<div class="notice">')[0]
        self.assertIn('Handoff withheld', example)
        self.assertIn('href="#card-0"', example)
        self.assertNotIn('Cleared for handoff', example)
        self.assertIn('href="#investigations"', top)

    def test_current_card_and_disputed_evidence(self):
        for verdict in ('confirmed', 'disputed'):
            with self.subTest(verdict=verdict):
                report = program(reviewed(waiting(action()), verdict), report=True)
                data = brief.build(pick(report), report, PROJECT)
                top = self.summary(data)
                self.assertIn('href="#coverage"', top)
                if verdict == 'confirmed':
                    card, = data['backlog']['items']
                    self.assertIn('href="#card-0"', top)
                    self.assertIn(escape(card['evidence'][0]['consequence']), top)
                    self.assertIn('Backlog example', top)
                else:
                    self.assertNotIn('class="effect"', top)
                    self.assertNotIn('href="#card-0"', top)
