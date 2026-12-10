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


async def test_after_commit_failure_new_later_request_restores_all_accepted_slots(repo, monkeypatch):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    original = repo.commit
    failed = False

    async def fail_once(*args):
        nonlocal failed
        if not failed:
            failed = True
            raise ConnectionError('Injected failure before durable commit')
        return await original(*args)

    monkeypatch.setattr(repo, 'commit', fail_once)
    e2 = event(seq=2, sid=session, amount=20)
    with pytest.raises(RuntimeError, match='Processing failed'):
        await send(d, e2)
    # No retry of seq2: arrival of seq3 must recover both accepted rows.
    e3 = event(seq=3, sid=session, amount=10)
    assert (await send(d, e3)).body['balance_after'] == 70
    state = await repo.load_session(session)
    assert state['skipped'] == []
    assert [e['seq'] for e in state['history']] == [1, 2, 3]
    assert (await send(d, e2)).body['balance_after'] == 80
    await d.close()


async def test_cancellation_after_durable_accept_does_not_make_slot_a_gap(repo, monkeypatch):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    original = repo.accept
    accepted = asyncio.Event()

    async def accept_then_interrupted(event, deadline):
        record = await original(event, deadline)
        if event['seq'] == 2:
            accepted.set()
            await asyncio.sleep(10)
        return record

    monkeypatch.setattr(repo, 'accept', accept_then_interrupted)
    e2 = event(seq=2, sid=session, amount=20)
    task = asyncio.create_task(send(d, e2))
    await accepted.wait()
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert (await repo.get_event(session, 2))['status'] is None
    result = await send(d, event(seq=3, sid=session, amount=10))
    assert result.body['balance_after'] == 70
    state = await repo.load_session(session)
    assert state['skipped'] == []
    assert [e['seq'] for e in state['history']] == [1, 2, 3]
    await d.close()


async def test_engine_exhausting_ingress_deadline_cannot_commit_late_debit(repo, monkeypatch):
    import app.ledger
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    original = app.ledger.apply_event

    def slow_engine(*args, **kwargs):
        time.sleep(.25)
        return original(*args, **kwargs)

    monkeypatch.setattr(app.ledger, 'apply_event', slow_engine)
    e2 = event(seq=2, sid=session, amount=20)
    try:
        await d.decide(e2, time.monotonic() + .15)
    except TimeoutError:
        pass
    await asyncio.sleep(.1)
    state = await repo.load_session(session)
    assert state['accounts']['A']['balance'] == 100
    assert [e['seq'] for e in state['history']] == [1]
    await d.close()


async def test_successful_commit_does_not_wait_on_redundant_state_reread(repo, monkeypatch):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    original = repo.load_session

    async def slow_read(*args):
        await asyncio.sleep(.25)
        return await original(*args)

    monkeypatch.setattr(repo, 'load_session', slow_read)
    result = await d.decide(event(seq=2, sid=session), time.monotonic() + .2)
    assert result.body['balance_after'] == 70
    await d.close()
