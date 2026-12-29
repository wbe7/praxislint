"""Build a local source distribution from a trusted committed revision, offline."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent


def git(*args, data=None):
    return subprocess.run(['git', '--no-replace-objects', '--no-lazy-fetch', *args], cwd=ROOT,
                          input=data, stdout=subprocess.PIPE, check=True).stdout


def sources(revision):
    entries = {}
    for item in git('ls-tree', '-rz', revision).split(b'\0'):
        if not item:
            continue
        meta, name = item.split(b'\t', 1)
        mode, kind, oid = meta.split()
        path = name.decode()
        if (mode not in (b'100644', b'100755') or kind != b'blob' or
                any(part in ('', '.', '..', '.git') for part in path.split('/')) or
                '\\' in path or not path.isprintable()):
            raise ValueError('Unexpected entry in release tree')
        if path in ('.gitignore', 'AGENTS.md'):
            continue
        entries[path] = oid
    blobs = git('cat-file','--batch',data=b''.join(oid+b'\n' for oid in entries.values()))
    offset = 0
    for path, oid in entries.items():
        end = blobs.index(b'\n',offset)
        actual, kind, length = blobs[offset:end].split()
        offset = end + 1 + int(length)
        if actual != oid or kind != b'blob' or blobs[offset:offset+1] != b'\n':
            raise ValueError('Incomplete source snapshot')
        yield path, blobs[end+1:offset]
        offset += 1


def build(output):
    output = Path(output).resolve()
    if output.exists() or output.is_relative_to(ROOT):
        raise ValueError('Choose a new output directory outside the source tree')
    revision = git('rev-parse','--verify','HEAD').decode().strip()
    items = dict(sources(revision))
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name, data in items.items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        for cmd in (['praxislint.py','check'], ['bundle.py', '--check']):
            subprocess.run([sys.executable, '-B', *cmd], cwd=work, check=True)
        skills = 'praxislint-skills.zip'
        items[skills] = (work / skills).read_bytes()
    items['REVISION'] = (revision + '\n').encode()
    items['CONTENTS.sha256'] = ''.join(
        f'{hashlib.sha256(data).hexdigest()}  {name}\n'
        for name, data in sorted(items.items())).encode()
    output.mkdir(mode=0o700)
    package = output / 'praxislint.zip'
    with ZipFile(package, 'x') as z:
        for name, data in sorted(items.items()):
            info = ZipInfo('praxislint/' + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    with ZipFile(package) as z:
        if z.testzip() or z.namelist() != ['praxislint/' + name for name in sorted(items)]:
            raise ValueError('Archive inventory mismatch')
        for name, data in items.items():
            if z.read('praxislint/' + name) != data:
                raise ValueError('Distribution content changed')
    (output / skills).write_bytes(items[skills])
    sums = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n'
                   for p in (package, output / skills))
    (output / 'SHA256SUMS').write_text(sums, encoding='utf8')
    print(revision, len(items), 'files')
    print(sums, end='')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    build(parser.parse_args().output)
