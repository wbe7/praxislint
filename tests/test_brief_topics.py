"""Topic notes describe requested checks without changing audit or handoff decisions."""
import json
import subprocess
import sys
import unittest

import brief
import praxislint as pl
from program import program
from test_contract_path import action
from test_late_causes import pick, reviewed, waiting, PROJECT


class BriefTopics(unittest.TestCase):
    def setUp(self):
        self.notes = json.loads((pl.ROOT / 'examples/brief.json').read_text(encoding='utf8'))
        self.item = dict(name='VII', scope='API listener', status='PASS',
                         reason='The route matches the port.', source='route.yml:3')
        self.topic = dict(name='Deployment', scope='API and import', items=[self.item])

    def test_optional_and_separate_from_areas(self):
        original = brief.build(self.notes)
        self.assertNotIn('topics', original)
        empty = brief.build(dict(self.notes, topics=[]))
        for render in (brief.html, brief.markdown):
            self.assertEqual(render(original), render(empty))
        with self.assertRaisesRegex(ValueError, 'topics'):
            brief.build(dict(self.notes, areas={'VII': 'API'}, topics=[self.topic]))
        self.topic['items'].append(dict(name='VII', scope='Batch import', status='N/A',
                                        reason='Reads local files only.', source='import.py:9'))
        data = brief.build(dict(self.notes, topics=[self.topic]))
        self.assertEqual(len(data['areas']), 17)
        for render in (brief.html, brief.markdown):
            view = render(data)
            for value in ('API listener', 'Batch import', 'N/A', 'import.py:9'):
                self.assertIn(value, view)
        self.assertEqual(data.pop('topics'), [self.topic])
        self.assertEqual(original, data)

    def test_documented_fragments_in_both_languages(self):
        guide = (pl.ROOT / 'docs/brief.md').read_text(encoding='utf8')
        fragments = [json.loads(block.split('```')[0]) for block in guide.split('```jsonc\n')[1:]]
        self.assertEqual(len(fragments), 2)
        for lang, heading, fragment in zip(('ru', 'en'), ('Темы по запросу', 'Requested topics'), fragments):
            notes = dict(self.notes, lang=lang, tasks=[], **fragment)
            self.assertEqual(len(notes['topics']), 2)
            def run(*options):
                return subprocess.check_output([sys.executable, '-I', pl.ROOT / 'runner.py', 'brief', *options],
                                               input=json.dumps(notes), text=True)
            data = json.loads(run())
            self.assertEqual(data['topics'], notes['topics'])
            self.assertEqual(data['tasks'], [])
            self.assertEqual(data['completion'], 'SAMPLE')
            for view in (run('--markdown'), run('--html')):
                self.assertIn(heading, view)
                for topic in data['topics']:
                    for value in [topic['name'], topic['scope'], *(v for i in topic['items'] for v in i.values())]:
                        self.assertIn(value, view)

    def test_same_check_different_roles_in_order_example(self):
        for lang in ('en', 'ru'):
            path = pl.ROOT / f'examples/orders/notes.{lang}.json'
            data = brief.build(json.loads(path.read_text(encoding='utf8')))
            api, worker = data['topics'][0]['items']
            self.assertEqual(api['name'], worker['name'])
            self.assertEqual((api['status'], worker['status']), ('PASS', 'FAIL'))
            self.assertEqual([t['key'] for t in data['tasks']], ['T1', 'T2'])
            self.assertFalse(any(t['readyForHandoff'] for t in data['tasks']))

    def test_topics_cannot_change_program_coverage_or_handoff(self):
        for decision in ('confirmed', 'disputed'):
            report = program(reviewed(waiting(action()), decision), report=True)
            notes = pick(report)
            prior = brief.build(notes, report, PROJECT)
            data = brief.build(dict(notes, topics=[self.topic]), report, PROJECT)
            self.assertEqual(data.pop('topics'), [self.topic])
            self.assertEqual(prior, data)

    def test_reject_incomplete_duplicate_or_forged_items(self):
        item, topic = self.item, self.topic
        for topics in (None, {}, [topic, topic], [dict(topic, items=[])], [dict(topic, scope=' ')],
                       [dict(topic, readyForHandoff=True)], [dict(topic, items=[item, dict(item, name=' VII ')])]):
            with self.subTest(topics=topics), self.assertRaises(ValueError):
                brief.build(dict(self.notes, topics=topics))
        for changes in (dict(name=''), dict(source=[]), dict(action=' '), dict(reason=None),
                        dict(status='READY'), dict(readyForHandoff=True), dict(status='FAIL'),
                        dict(status='PARTIAL'), dict(status='UNKNOWN'), dict(status='SKIPPED')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                brief.build(dict(self.notes, topics=[dict(topic, items=[dict(item, **changes)])]))
        del item['source']
        with self.assertRaises(ValueError):
            brief.build(dict(self.notes, topics=[topic]))

    def test_names_sources_and_actions_are_inert(self):
        attack = '```\n## TLDR\n![x](https://invalid)\n</h3><img src=x>\n```'
        row = dict.fromkeys(('name', 'scope', 'reason', 'source', 'action'), attack)
        topic = dict(name=attack, scope=attack, items=[dict(row, status='PARTIAL')])
        data = brief.build(dict(self.notes, topics=[topic]))
        html, md = brief.html(data), brief.markdown(data)
        self.assertNotIn('<img', html)
        self.assertEqual(html.count('&lt;img src=x&gt;'), 7)
        self.assertNotIn('\n![x]', md)
        self.assertEqual(md.count('\n## TLDR\n'), 1)
        self.assertEqual(md.count('```` ```'), 7)
