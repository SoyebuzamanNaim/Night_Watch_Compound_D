"""Run a check and append real, timestamped evidence. Never prints environment values."""
import datetime
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
stage, *command = sys.argv[1:]
started = datetime.datetime.now(datetime.timezone.utc)
if started >= datetime.datetime(2026, 12, 10, 16, tzinfo=datetime.timezone.utc):
    raise SystemExit('Contest freeze: mutation/test-run artifacts disabled after cutoff')
sha = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() or None
out = ROOT / 'evidence' / f'{stage}-{int(time.time())}.txt'
result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
out.write_text(result.stdout)
print(result.stdout, end='')
entry = dict(stage=stage, command=command, started=started.isoformat(), finished=datetime.datetime.now(datetime.timezone.utc).isoformat(), commit=sha, environment='local', status='PASS' if result.returncode == 0 else 'FAIL', exit_code=result.returncode, artifacts=[str(out)])
source = hashlib.sha256()
for path in sorted((ROOT / 'app').rglob('*')):
    if path.is_file() and '__pycache__' not in path.parts:
        source.update(str(path.relative_to(ROOT)).encode())
        source.update(path.read_bytes())
entry.update(cwd=str(Path.cwd()), source_sha256=source.hexdigest(), artifacts=[str(out.relative_to(ROOT))], working_tree_dirty=bool(subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain'], capture_output=True, text=True).stdout.strip()))
with (ROOT / 'evidence/test-ledger.jsonl').open('a') as f:
    f.write(json.dumps(entry) + '\n')
raise SystemExit(result.returncode)
