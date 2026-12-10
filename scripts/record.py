"""Run a check and append real, timestamped evidence. Never prints environment values."""
import datetime
import json
from pathlib import Path
import subprocess
import sys
import time

stage, *command = sys.argv[1:]
started = datetime.datetime.now(datetime.timezone.utc)
if started >= datetime.datetime(2026, 12, 10, 16, tzinfo=datetime.timezone.utc):
    raise SystemExit('Contest freeze: mutation/test-run artifacts disabled after cutoff')
sha = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() or None
out = Path('evidence') / f'{stage}-{int(time.time())}.txt'
result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
out.write_text(result.stdout)
print(result.stdout, end='')
entry = dict(stage=stage, command=command, started=started.isoformat(), finished=datetime.datetime.now(datetime.timezone.utc).isoformat(), commit=sha, environment='local', status='PASS' if result.returncode == 0 else 'FAIL', exit_code=result.returncode, artifacts=[str(out)])
with open('evidence/test-ledger.jsonl', 'a') as f:
    f.write(json.dumps(entry) + '\n')
raise SystemExit(result.returncode)
