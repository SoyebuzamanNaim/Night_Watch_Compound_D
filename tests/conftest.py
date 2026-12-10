import shlex
from pathlib import Path

import pytest

from app.db import PostgresRepository
from app.settings import Settings


@pytest.fixture
async def repo():
    # Explicit local disposable database only; never read a production DATABASE_URL for tests.
    local = Path('.env.local')
    if not local.exists():
        pytest.fail('Run scripts/local_database.py and migration; required real PostgreSQL tests cannot be skipped')
    env = dict(line.split('=', 1) for line in local.read_text().splitlines() if '=' in line)
    uri = shlex.split(env['DATABASE_URL'])[0]
    r = PostgresRepository(Settings(database_url=uri, app_env='local'))
    await r.start()
    try:
        yield r
    finally:
        await r.close()
