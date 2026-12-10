"""Run real HTTP+compiler locally and save internal timing evidence on shutdown."""
import asyncio
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

for filename in sys.argv[1:] or ('.env.secrets', '.env.local'):
    path = Path(filename)
    if path.exists():
        for line in path.read_text().splitlines():
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ[key] = shlex.split(value)[0] if value else ''


async def run():
    import uvicorn

    from app.main import create_app
    application = create_app()
    server = uvicorn.Server(uvicorn.Config(application, host='127.0.0.1', port=8000, workers=1, access_log=False))
    await server.serve()
    if hasattr(application.state, 'dispatcher'):
        dispatcher = application.state.dispatcher
        report = {'environment': 'local HTTP server', 'database': 'Supabase' if os.environ.get('APP_ENV') == 'production' else 'local PostgreSQL',
                  'finished': datetime.now(timezone.utc).isoformat(), 'hosted_render': False,
                  'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
                  'requests': dispatcher.metrics, 'pool_wait_ms': list(application.state.repository.pool_wait_ms),
                  'compiler_diagnostics': list(getattr(dispatcher.compiler, 'diagnostics', []))}
        Path('evidence/runtime-local-metrics.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print('Internal local timing evidence saved; no hosted latency claim')


if __name__ == '__main__':
    asyncio.run(run())
