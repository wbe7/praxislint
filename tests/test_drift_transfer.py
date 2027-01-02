"""Take the documented sample and a standalone skill to a fresh review folder."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import bundle


class DriftTransfer(unittest.TestCase):
    def test_relocate_and_lose_a_primary_source(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        package = root / 'kit.zip'
        bundle.build(package)
        with ZipFile(package) as archive:
            archive.extractall(root)
        skill = root / bundle.REVIEW
        guide = (skill / 'references/drift.md').read_text(encoding='utf8')
        sample = json.loads(guide.split('```json\n', 1)[1].split('```')[0])
        cmd = [sys.executable, '-I', skill / 'scripts/runner.py', 'drift', '--project', 'project.json']
        work = root / 'author'
        sources = work / 'demo-1'
        sources.mkdir(parents=True)
        (sources / 'contract.md').write_text('\n' * 3 + 'Signal a failed export.')
        (sources / 'export.py').write_text('\n' * 20 + 'if disk_full: exit(1)')
        (work / 'project.json').write_text(json.dumps({'id': sample['projectId']}))
        report = json.dumps(sample).encode()
        (work / 'report-1.json').write_bytes(report)
        (work / 'drift-1.json').write_bytes(subprocess.check_output(cmd, cwd=work, input=report))

        # Run the checksum example verbatim, without a shell or installed skills.
        commands = (part.split('```')[0] for part in guide.split('```sh\n')[1:])
        block, = (command for command in commands if 'sha256' in command)
        python, *args = shlex.split(block)
        self.assertEqual(python, 'python3')
        verify = [sys.executable, *args]
        frozen = subprocess.check_output(verify, cwd=work)
        self.assertEqual(len(frozen.splitlines()), 5)
        moved = work.rename(root / 'clean session')
        self.assertEqual(subprocess.check_output(verify, cwd=moved), frozen)
        current = dict(sample, revision='demo-2', checks=[])
        data = subprocess.check_output([*cmd, '--previous', 'drift-1.json'],
                                       cwd=moved, input=json.dumps(current).encode())
        row, = json.loads(data)['items']
        self.assertEqual(row['transition'], 'not_checked')
        self.assertEqual(row['before']['evidence'][0]['source'], sample['checks'][0]['source'])
        source = moved / 'demo-1/export.py'
        source.write_text('different revision')
        self.assertNotEqual(subprocess.check_output(verify, cwd=moved), frozen)
        source.unlink()
        missing = subprocess.run(verify, cwd=moved, capture_output=True)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn(b'Request original', missing.stderr)
        self.assertIn(b'demo-1/export.py', missing.stderr)
