"""Load an explicit ignored env file into one child command, without echoing values."""
import os
import shlex
import sys
from pathlib import Path

if len(sys.argv) < 4 or sys.argv[2] != '--':
    raise SystemExit('Usage: python scripts/with_env.py FILE -- COMMAND [ARGS...]')
for number, line in enumerate(Path(sys.argv[1]).read_text().splitlines(), 1):
    if not line or line.lstrip().startswith('#'):
        continue
    try:
        name, value = line.split('=', 1)
        words = shlex.split(value)
        os.environ[name] = words[0] if words else ''
    except (ValueError, IndexError):
        raise SystemExit(f'Invalid env syntax on line {number}') from None
os.execvpe(sys.argv[3], sys.argv[3:], os.environ)
