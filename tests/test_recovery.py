import asyncio
import time
from datetime import datetime, timedelta, timezone

import pytest

from app.dispatcher import Dispatcher
from tests.builders import compiled, compiled_rule, event
from tests.compiler_stubs import StubCompiler
from tests.test_dispatcher import send, sid, start


async def test_restart_exact_reply_and_all_financial_state(repo):
    compiler = StubCompiler(artifact=compiled(compiled_rule('HOLD')))
    d = Dispatcher(repo, compiler)
    session = sid()
    await start(d, session)
    held = event('TRANSFER', seq=2, sid=session, rail='INTERNAL')
    held['counterparty']['account_id'] = 'B'
    first = await send(d, held)
    await send(d, event('ANALYST_VERDICT', seq=3, sid=session, ref_seq=2, verdict='LEGIT'))
    await d.close()
    await repo.close()
    await repo.start()
    recovered = Dispatcher(repo, compiler)
    await recovered.recover()
    assert await send(recovered, held) == first
    state = await repo.load_session(session)
    assert state['accounts']['A']['balance'] == 70
    assert state['accounts']['B']['balance'] == 40
    assert state['holds']['2']['resolved'] is True
    assert state['capacity']['2026-12-10T22'] == 1
    await send(recovered, event('ANALYST_VERDICT', seq=4, sid=session, ref_seq=2, verdict='LEGIT'))
    assert (await repo.load_session(session))['accounts']['B']['balance'] == 40
    await recovered.close()


async def test_commit_failure_no_speculative_effect_and_retry(repo, monkeypatch):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    original = repo.commit
    calls = 0

    async def fail_once(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ConnectionError('Injected precommit failure')
        return await original(*args)

    monkeypatch.setattr(repo, 'commit', fail_once)
    e = event(seq=2, sid=session)
    with pytest.raises(RuntimeError, match='Processing failed'):
        await send(d, e)
    assert (await repo.load_session(session))['accounts']['A']['balance'] == 100
    assert (await repo.get_event(session, 2))['status'] is None
    assert (await send(d, e)).body['balance_after'] == 70
    assert calls == 2
    await d.close()


async def test_uncertain_commit_rereads_instead_of_double_debit(repo, monkeypatch):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    original = repo.commit

    async def committed_but_disconnected(*args):
        await original(*args)
        raise ConnectionError('Injected lost commit acknowledgement')

    monkeypatch.setattr(repo, 'commit', committed_but_disconnected)
    e = event(seq=2, sid=session)
    first = await send(d, e)
    assert first.body['balance_after'] == 70
    assert await send(d, e) == first
    assert len((await repo.load_session(session))['history']) == 2
    await d.close()


async def test_recovery_of_durable_pending_and_gap_timer(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    e = event(seq=3, sid=session)
    task = asyncio.create_task(send(d, e))
    await asyncio.sleep(.3)
    await d.close()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    before = time.monotonic()
    recovered = Dispatcher(repo, StubCompiler())
    await recovered.recover()
    result = await send(recovered, e)
    assert result.body['balance_after'] == 70
    # Original 1500ms timer was preserved, not restarted.
    assert .9 < time.monotonic() - before < 1.5
    assert (await repo.load_session(session))['skipped'] == [[2, 2]]
    await recovered.close()


async def test_expired_pending_recovery_never_debits_late(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    await d.close()
    e = event(seq=2, sid=session)
    await repo.accept(e, datetime.now(timezone.utc) - timedelta(seconds=1))
    recovered = Dispatcher(repo, StubCompiler())
    await recovered.recover()
    result = await send(recovered, e)
    assert result.status == 503  # Explicit infrastructure expiry, never a fake bank outcome.
    state = await repo.load_session(session)
    assert state['accounts']['A']['balance'] == 100
    assert [e['seq'] for e in state['history']] == [1]
    assert state['skipped'] == [[2, 2]]
    await recovered.close()
