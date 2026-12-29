"""Preview registrations against declared addresses without adding operations."""
from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import unittest

import discovery
import survey
from program import program
from test_waves import plan


class BoundaryPreview(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = root = Path(directory.name)

        def git(*args):
            return subprocess.check_output(['git','-C',root,*args],text=True).strip()

        git('init','-q')
        (root/'console.js').write_text("""// switch (command) { case 'example': return demo() }
const note = "tool.command('help')";
function run(command) {
  switch (command) {
    case 'list': return list()
    case 'purge': return clear()
  }
  switch (color) { case 'red': return warn() }
}
const rows = ['a']
function list() { return rows.slice() }
function clear() { rows.length = 0 }
run(process.argv[2])
""")
        (root/'in.ts').write_text("""bus.on('refresh', reload)
bus.on('refresh', reload)
bus.once('warm', cache)
bus.emit('updated', true)
window.dispatchEvent(new Event('updated'))
panel.addEventListener('change', refresh)
const help = "bus.on('example', replay)";
bus.on('ignored', null)
bus.on('secret', ignored)
function reload() { rows = readRows() }
function cache() { index = new Map(rows) }
function refresh() { panel.render(index) }
""")
        (root/'secret.js').write_text("tool.command('hidden')")
        git('add','.')
        git('-c','user.name=test','-c','user.email=t@example.org','commit','-qm','fixture')
        self.m = discovery.discover(root,git('rev-parse','HEAD'),registrations=True)
        (root/'in.ts').write_text("bus.on('uncommitted', foo)")

    def add(self, name, source, effect):
        self.m['audit']['operations'].append(dict(component='local',operation=name,paths=[name],
            entries=[],source=source,effect=effect,risk='medium',reason='distinct effect'))

    def preview(self, mode):
        return program(self.m,estimate=True,mode=mode,repo=self.root)

    def test_dispatch_and_listeners_are_leads_until_explicitly_mapped(self):
        self.add('dispatch','console.js:4','choose a command')
        original = deepcopy(self.m)
        for mode in ('deep','full','exhaustive'):
            preview = self.preview(mode)
            self.assertEqual(preview['paths'],2)
            review = preview['mapReview']['boundaries']
            self.assertFalse(review['truncated'])
            sites = {s['label']:s['locations'] for s in review['sites']}
            self.assertEqual(len(review['sites']),5)
            self.assertEqual(sites, {'list':{'console.js:5':[]},'purge':{'console.js:6':[]},
                'refresh':{'in.ts:1':[],'in.ts:2':[]},'warm':{'in.ts:3':[]},
                'change':{'in.ts:6':['operation/1']}})
        self.assertEqual(original,self.m)
        self.m['audit']['operations'].pop()
        self.add('list','console.js:5','read names')
        self.add('purge','console.js:6','remove stored records')
        self.add('refresh','in.ts:1, in.ts:2','reload data')
        self.add('warm','in.ts:3','rebuild cache')
        preview = self.preview('exhaustive')
        self.assertFalse(preview['inventoryCheck']['mapSources']['open'])
        self.assertEqual(preview['paths'],5)
        self.assertTrue(all(refs for site in preview['mapReview']['boundaries']['sites']
                            for refs in site['locations'].values()))
        state = program(self.m, mode='exhaustive', repo=self.root)
        self.assertEqual(state['plan'],self.m)
        self.assertEqual(self.m['inventoryDigest'],original['inventoryDigest'])
        self.assertNotIn('boundaries',state['inventoryCheck'])
        paths = [p['operation'] for task in state['jobs']+state['queue'] if task['intent']=='trace'
                 for p in task['paths']]
        self.assertEqual(sorted(paths),sorted(op['operation'] for op in self.m['audit']['operations']))

    def test_exclusion_and_same_label_at_different_addresses(self):
        op, = self.m['audit']['operations']
        self.m['excluded'] = [dict(entries=op['entries'],source='in.ts:6',reason='UI outside review')]
        self.m['audit']['operations'] = []
        self.add('warm','console.js:5','other effect')
        sites = self.preview('full')['mapReview']['boundaries']['sites']
        locations = {s['label']:s['locations'] for s in sites}
        self.assertEqual(locations['change'],{'in.ts:6':['exclusion/1']})
        self.assertEqual(locations['warm'],{'in.ts:3':[]})
        self.assertEqual(locations['list'],{'console.js:5':['operation/1']})

    def test_no_snapshot_grouping_and_bounded_scan(self):
        m = plan(2)
        ops = m['audit']['operations']
        ops.pop()
        ops[0].update(entries=['E1','E2'],paths=['E1','E2'])
        preview = program(m,estimate=True)
        self.assertIsNone(preview['mapReview']['boundaries'])
        self.assertEqual(preview['mapReview']['grouped'],[1])
        for mode in ('quick','standard'):
            self.assertNotIn('mapReview',program(m,mode=mode,estimate=True))
        files = {'cmd.py':'''commands.add_parser("pack")
# commands.add_parser("ignore")
commands.add_parser("unpack")''',
                 'demo.js':"app.command('sync')\napp.on('sync', first)\napp.on('sync', second)",
                 'large.js':' ' * 65537, 'vendor/lib.js':"tool.command('ignored')"}
        review = survey.boundary_review(m,files)
        self.assertEqual([r['label'] for r in review['sites']],['pack','unpack','sync','sync','sync'])
        self.assertEqual(review['stats']['registrationLimit'],1)
        review = survey.boundary_review(m,{'many.js':"app.command('sync')\n" * 257})
        self.assertEqual(len(review['sites']),256)
        self.assertTrue(review['truncated'])
