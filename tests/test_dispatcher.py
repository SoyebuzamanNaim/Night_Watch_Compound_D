import asyncio
import time
import uuid
from copy import deepcopy

import pytest

from app.dispatcher import Dispatcher
from app.models import APIError
from app.validation import validate_event
from tests.builders import compiled, compiled_rule, event
from tests.compiler_stubs import StubCompiler


def sid():
    return 'dispatch-' + uuid.uuid4().hex


async def send(dispatcher, e):
    return await dispatcher.decide(validate_event(e), time.monotonic() + 7.3)


async def start(dispatcher, session, **kwargs):
    return await send(dispatcher, event('SESSION_START', seq=1, sid=session, **kwargs))


async def test_missing_earlier_enters_without_blocking_and_competing_debits(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    t4 = asyncio.create_task(send(d, event(seq=4, sid=session, amount=20)))
    await asyncio.sleep(.02)
    t3 = asyncio.create_task(send(d, event(seq=3, sid=session, amount=60)))
    await asyncio.sleep(.02)
    r2 = await send(d, event(seq=2, sid=session, amount=60))
    r3, r4 = await asyncio.gather(t3, t4)
    assert r2.body['balance_after'] == 40
    assert r3.body['reason_codes'] == ['INSUFFICIENT_FUNDS']
    assert r4.body['balance_after'] == 20
    state = await repo.load_session(session)
    assert [e['seq'] for e in state['history']] == [1, 2, 3, 4]
    await d.close()


@pytest.mark.parametrize('next_received', [3, 4])
async def test_assumption_gap_skip_and_stale(repo, next_received):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    before = time.monotonic()
    r = await send(d, event(seq=next_received, sid=session))
    elapsed = time.monotonic() - before
    assert 1.4 <= elapsed < 2.5
    assert r.body['balance_after'] == 70
    with pytest.raises(APIError, match='STALE_SEQ'):
        await send(d, event(seq=2, sid=session))
    state = await repo.load_session(session)
    assert state['skipped'] == [[2, next_received - 1]]
    assert [e['seq'] for e in state['history']] == [1, next_received]
    await d.close()


async def test_assumption_gap_is_not_extended_by_duplicates_and_later_arrivals(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    e3 = event(seq=3, sid=session, amount=10)
    before = time.monotonic()
    t3 = asyncio.create_task(send(d, e3))
    await asyncio.sleep(.7)
    dup = asyncio.create_task(send(d, e3))
    t4 = asyncio.create_task(send(d, event(seq=4, sid=session, amount=10)))
    results = await asyncio.gather(t3, dup, t4)
    assert time.monotonic() - before < 2.1
    assert results[0] == results[1]
    assert results[2].body['balance_after'] == 80
    await d.close()


async def test_concurrent_duplicates_mismatch_and_replay_after_updates(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    await start(d, session)
    e = event(seq=2, sid=session)
    results = await asyncio.gather(*(send(d, deepcopy(e)) for _ in range(30)))
    assert all(r == results[0] for r in results)
    assert results[0].body['balance_after'] == 70
    with pytest.raises(APIError, match='PAYLOAD_MISMATCH'):
        await send(d, dict(e, amount=31))
    await send(d, event('RULES_UPDATE', seq=3, sid=session))
    await send(d, event('SESSION_END', seq=4, sid=session))
    assert await send(d, e) == results[0]
    assert len((await repo.load_session(session))['history']) == 4
    await d.close()


async def test_invalid_then_valid_same_slot_and_session_isolation(repo):
    d = Dispatcher(repo, StubCompiler())
    a, b = sid(), sid()
    await asyncio.gather(start(d, a), start(d, b))
    with pytest.raises(APIError, match='INVALID_FIELD'):
        await send(d, event(seq=2, sid=a, amount=True))
    result = await send(d, event(seq=2, sid=a, amount=60))
    assert result.body['balance_after'] == 40
    assert (await repo.load_session(b))['accounts']['A']['balance'] == 100
    assert (await repo.load_session(a))['history'][-1]['amount'] == 60
    await d.close()


async def test_failed_compile_consumed_replayed_and_update_waits_its_turn(repo):
    compiler = StubCompiler(fail=True)
    d = Dispatcher(repo, compiler)
    session = sid()
    e1 = event('SESSION_START', seq=1, sid=session)
    first = await send(d, e1)
    assert first.status == 422
    assert await send(d, e1) == first
    assert compiler.calls == 1
    assert (await repo.load_session(session))['next_seq'] == 2
    compiler.fail = False
    compiler.artifact = compiled(compiled_rule('DECLINE'))
    update = asyncio.create_task(send(d, event('RULES_UPDATE', seq=3, sid=session)))
    await asyncio.sleep(.03)
    before_update = await send(d, event(seq=2, sid=session, amount=10))
    assert before_update.body['decision'] == 'APPROVE'
    assert (await update).status == 200
    assert (await send(d, event(seq=4, sid=session))).body['decision'] == 'DECLINE'
    await d.close()


async def test_unknown_session_and_account_change_nothing(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    with pytest.raises(APIError, match='UNKNOWN_SESSION'):
        await send(d, event(sid=session))
    assert await repo.get_event(session, 2) is None
    await start(d, session)
    with pytest.raises(APIError, match='UNKNOWN_ACCOUNT'):
        await send(d, event(sid=session, account_id='missing'))
    assert await repo.get_event(session, 2) is None
    assert (await send(d, event(sid=session))).body['balance_after'] == 70
    await d.close()
