"""Actual authorized Supabase pooler tests, isolated by fresh synthetic session IDs.

Set RUN_SUPABASE_TESTS=1 explicitly; a skipped gate is visible, never a mock pass.
"""
import os
import shlex
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.db import PostgresRepository
from app.dispatcher import Dispatcher
from app.models import Transition
from app.settings import Settings
from tests.builders import compiled, compiled_rule, event
from tests.compiler_stubs import StubCompiler
from tests.test_dispatcher import send, start

pytestmark = [pytest.mark.supabase, pytest.mark.skipif(os.environ.get('RUN_SUPABASE_TESTS') != '1',
              reason='Requires explicit authorized Supabase run; not local/mock evidence')]


@pytest.fixture
async def supabase_repo():
    path = Path('.env.secrets')
    env = {k: shlex.split(v)[0] if v else '' for k, v in
           (line.split('=', 1) for line in path.read_text().splitlines() if line and not line.startswith('#'))}
    r = PostgresRepository(Settings(database_url=env['DATABASE_URL'], app_env='production'))
    await r.start()
    try:
        yield r
    finally:
        await r.close()


async def test_supabase_tls_schema_integer_roundtrip_and_transaction_rollback(supabase_repo):
    repo = supabase_repo
    assert await repo.pool.fetchval('SELECT max(version) FROM night_watch.schema_version') == 1
    session = 'supabase-atomic-' + uuid.uuid4().hex
    e = event('SESSION_START', seq=1, sid=session)
    await repo.accept(e, datetime.now(timezone.utc) + timedelta(seconds=7))
    from app.ledger import initial_state
    state = initial_state(e)
    state['next_seq'] = 2
    state['accounts']['A']['balance'] = 10**80 + 1
    with pytest.raises(Exception):
        await repo.commit(e, Transition(state, 200, {'bad': float('nan')}), 1)
    assert await repo.load_session(session) is None
    assert (await repo.get_event(session, 1))['status'] is None
    await repo.commit(e, Transition(state, 200, {'balance_after': 10**80 + 1}), 1)
    assert (await repo.get_event(session, 1))['body']['balance_after'] == 10**80 + 1
    assert (await repo.load_session(session))['accounts']['A']['balance'] == 10**80 + 1


async def test_supabase_hold_capture_duplicates_and_restart(supabase_repo):
    repo = supabase_repo
    compiler = StubCompiler(compiled(compiled_rule('HOLD')))
    dispatcher = Dispatcher(repo, compiler)
    session = 'supabase-restart-' + uuid.uuid4().hex
    await start(dispatcher, session)
    transfer = event('TRANSFER', seq=2, sid=session, rail='INTERNAL')
    transfer['counterparty']['account_id'] = 'B'
    original = await send(dispatcher, transfer)
    assert original.body['balance_after'] == 70
    await send(dispatcher, event('ANALYST_VERDICT', seq=3, sid=session, ref_seq=2, verdict='LEGIT'))
    await dispatcher.close()
    await repo.close()
    await repo.start()
    restarted = Dispatcher(repo, compiler)
    await restarted.recover()
    assert await send(restarted, transfer) == original
    await send(restarted, event('ANALYST_VERDICT', seq=4, sid=session, ref_seq=2, verdict='LEGIT'))
    state = await repo.load_session(session)
    assert (state['accounts']['A']['balance'], state['accounts']['B']['balance']) == (70, 40)
    assert state['holds']['2']['resolved'] is True
    assert state['capacity']['2026-12-10T22'] == 1
    await restarted.close()
