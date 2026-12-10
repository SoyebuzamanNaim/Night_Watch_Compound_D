"""Load only explicit local secret files and run the real production compiler locally."""
import os
from pathlib import Path
import shlex
import sys

for filename in ('.env.secrets', '.env.local'):
    path = Path(filename)
    if path.exists():
        for line in path.read_text().splitlines():
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ[key] = shlex.split(value)[0] if value else ''
# .env.local intentionally overrides DB only: never silently replace the real compiler.
os.execv(sys.executable, [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000', '--workers', '1', '--no-access-log'])
