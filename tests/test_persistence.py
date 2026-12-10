import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models import APIError, Transition
from tests.builders import event


def state(balance=100):
    return {'config': {}, 'next_seq': 2, 'accounts': {'A': {'balance': balance, 'frozen': False}},
            'history': [], 'skipped': [], 'holds': {}, 'capacity': {}, 'confirmed_fraud': [], 'compiled': {}}


async def test_real_postgres_exact_numbers_replay_and_conflict(repo):
    sid = 'persist-' + uuid.uuid4().hex
    e = event('SESSION_START', seq=1, sid=sid)
    deadline = datetime.now(timezone.utc) + timedelta(seconds=7)
    await repo.accept(e, deadline)
    big = 10**80 + 1
    t = Transition(state(big), 200, {'balance_after': big})
    result = await repo.commit(e, t, 1)
    assert result.body['balance_after'] == big
    assert (await repo.load_session(sid))['accounts']['A']['balance'] == big
    assert (await repo.get_event(sid, 1))['body']['balance_after'] == big
    assert (await repo.accept(dict(reversed(list(e.items()))), deadline))['status'] == 200
    changed = dict(e, extra=True)
    with pytest.raises(APIError, match='PAYLOAD_MISMATCH'):
        await repo.accept(changed, deadline)
    assert (await repo.get_event(sid, 1))['payload'] != ''


async def test_failed_transaction_rolls_back_state_and_reply(repo):
    sid = 'rollback-' + uuid.uuid4().hex
    e = event('SESSION_START', seq=1, sid=sid)
    await repo.accept(e, datetime.now(timezone.utc) + timedelta(seconds=7))
    # JSON NaN serialization fails inside the state/result transaction.
    bad = Transition(state(), 200, {'bad': float('nan')})
    with pytest.raises(Exception):
        await repo.commit(e, bad, 1)
    assert await repo.load_session(sid) is None
    assert (await repo.get_event(sid, 1))['status'] is None
    # Same accepted payload remains pending and can be safely committed.
    assert (await repo.commit(e, Transition(state(), 422, {'error': 'COMPILATION_FAILED'}), 1)).status == 422
    await repo.close()
    await repo.start()
    assert (await repo.get_event(sid, 1))['body'] == {'error': 'COMPILATION_FAILED'}


async def test_validation_cannot_write_or_consume_slot(repo):
    from app.validation import validate_event
    sid = 'invalid-' + uuid.uuid4().hex
    with pytest.raises(APIError):
        validate_event(event(sid=sid, amount=True))
    assert await repo.get_event(sid, 2) is None
    assert await repo.load_session(sid) is None
    valid = validate_event(event(sid=sid))
    assert valid['seq'] == 2


async def test_postgres_json_integer_beyond_default_python_digit_limit(repo):
    sid = 'huge-' + uuid.uuid4().hex
    e = event('SESSION_START', seq=1, sid=sid)
    await repo.accept(e, datetime.now(timezone.utc) + timedelta(seconds=7))
    huge = 10**5000 + 1
    await repo.commit(e, Transition(state(huge), 200, {'balance_after': huge}), 1)
    assert (await repo.load_session(sid))['accounts']['A']['balance'] == huge
    assert (await repo.get_event(sid, 1))['body']['balance_after'] == huge
