"""Review commands in a packaged skill."""
from pathlib import Path
import sys

if __name__ == '__main__':
    scripts = Path(__file__).resolve().parent
    if not (scripts / 'praxislint.py').is_file():
        raise SystemExit('Missing praxislint.py. Install praxislint-skills.zip from GitHub Releases, not the source templates.')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(scripts))
    import praxislint
    praxislint.CAT = scripts.parent / 'references'
    praxislint.review_main()
