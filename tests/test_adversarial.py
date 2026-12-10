"""Independent invariants over real local PostgreSQL; compiler calls are stubbed."""
import asyncio
from copy import deepcopy
from itertools import permutations

import pytest

from app.dispatcher import Dispatcher
from tests.builders import compiled, compiled_rule, event
from tests.compiler_stubs import StubCompiler
from tests.test_dispatcher import send, sid


def begin_event(session, rules=None, balance=100, capacity=5):
    e = event('SESSION_START', seq=1, sid=session)
    e['config']['accounts'][0]['balance'] = balance
    e['config']['hold_capacity_per_hour'] = capacity
    # This isolated stub returns the independently authored AST as its artifact.
    e['config']['rules'] = rules or compiled()
    return e


def transfer(session, seq, amount, source='A', receiver='B', internal=True):
    e = event('TRANSFER', seq=seq, sid=session, amount=amount, account_id=source,
              rail='INTERNAL' if internal else 'NPSB')
    e['counterparty']['account_id'] = receiver
    if source == 'B':
        e['customer']['id'] = 'C2'
    return e


def without_session_ids(state):
    normalized = deepcopy(state)
    for e in normalized['history']:
        e.pop('session_id', None)
    return normalized


async def apply_wave(dispatcher, events, order):
    tasks = {}
    for seq in order:
        tasks[seq] = asyncio.create_task(send(dispatcher, deepcopy(events[seq])))
        await asyncio.sleep(.002)
    await asyncio.gather(*tasks.values())
    return {seq: task.result() for seq, task in tasks.items()}


async def test_interleaved_sessions_match_independent_nights_with_same_identifiers(repo):
    """Permuting independent sessions cannot share holds, fraud, freeze or history."""
    d = Dispatcher(repo, StubCompiler())
    hold = compiled(compiled_rule('HOLD'))
    confirmed = compiled(compiled_rule('DECLINE', fact='counterparty.confirmed_fraud', op='eq', value=True))

    async def scenario(interleaved):
        a, b = sid(), sid()
        await asyncio.gather(send(d, begin_event(a, hold)), send(d, begin_event(b, balance=200)))
        a_events = {
            2: transfer(a, 2, 30),
            3: event('ANALYST_VERDICT', seq=3, sid=a, ref_seq=2, verdict='FRAUD'),
            4: event('RULES_UPDATE', seq=4, sid=a, rules=confirmed),
            5: transfer(a, 5, 20, internal=False),
        }
        b_events = {
            2: transfer(b, 2, 30),
            3: event('LOGIN', seq=3, sid=b),
            4: event('RULES_UPDATE', seq=4, sid=b, rules=confirmed),
            5: transfer(b, 5, 20, internal=False),
        }
        if interleaved:
            a_results, b_results = await asyncio.gather(
                apply_wave(d, a_events, [5, 3, 4, 2]), apply_wave(d, b_events, [4, 2, 5, 3]))
        else:
            a_results = {seq: await send(d, e) for seq, e in a_events.items()}
            b_results = {seq: await send(d, e) for seq, e in b_events.items()}
        a_state, b_state = await repo.load_session(a), await repo.load_session(b)
        assert a_state['accounts']['A']['balance'] == 100
        assert a_state['accounts']['B']['balance'] == 10
        assert a_state['confirmed_fraud'] == ['B']
        assert a_state['capacity'] == {'2026-12-10T22': 1}
        assert a_state['holds']['2']['resolved'] is True
        assert a_results[5].body['decision'] == 'DECLINE'
        assert b_state['accounts']['A']['balance'] == 150
        assert b_state['accounts']['B']['balance'] == 40
        assert b_state['confirmed_fraud'] == []
        assert b_state['holds'] == {} and b_state['capacity'] == {}
        assert b_results[5].body['decision'] == 'APPROVE'
        return a_results, b_results, without_session_ids(a_state), without_session_ids(b_state)

    try:
        assert await scenario(True) == await scenario(False)
    finally:
        await d.close()


@pytest.mark.parametrize('arrival_order', list(permutations([2, 3, 4, 5])))
async def test_all_four_event_arrival_permutations_keep_same_financial_results(repo, arrival_order):
    """24 allowed waves produce one ordered outcome, independent of arrival order."""
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    try:
        await send(d, begin_event(session))
        events = {
            2: transfer(session, 2, 60),
            3: transfer(session, 3, 20, source='B', receiver='A'),
            4: event('BILL_PAY', seq=4, sid=session, amount=30),
            5: transfer(session, 5, 10, source='B', receiver='A'),
        }
        results = await apply_wave(d, events, arrival_order)
        assert [results[seq].body['decision'] for seq in range(2, 6)] == ['APPROVE'] * 4
        assert [results[seq].body['balance_after'] for seq in range(2, 6)] == [40, 50, 30, 40]
        state = await repo.load_session(session)
        assert {account: row['balance'] for account, row in state['accounts'].items()} == {'A': 40, 'B': 40}
        assert sum(row['balance'] for row in state['accounts'].values()) == 110 - 30
        assert [e['seq'] for e in state['history']] == [1, 2, 3, 4, 5]
        assert state['skipped'] == []
        assert state['holds'] == {} and state['capacity'] == {}
    finally:
        await d.close()


async def test_duplicate_storm_cannot_repeat_holds_capacity_history_or_resolutions(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    try:
        await send(d, begin_event(session, compiled(compiled_rule('HOLD')), balance=1000, capacity=2))
        events = {2: transfer(session, 2, 30), 3: event('CARD_TXN', seq=3, sid=session, amount=20),
                  4: event('BILL_PAY', seq=4, sid=session, amount=10)}
        tasks = [(seq, asyncio.create_task(send(d, deepcopy(events[seq]))))
                 for seq in [4, 3, 2] for _ in range(10)]
        await asyncio.gather(*(task for _, task in tasks))
        originals = {}
        for seq, task in tasks:
            originals.setdefault(seq, task.result())
            assert task.result() == originals[seq]
        assert [originals[seq].body['decision'] for seq in [2, 3, 4]] == ['HOLD', 'HOLD', 'APPROVE']
        assert originals[4].body['reason_codes'] == ['HOLD_CAPACITY_EXCEEDED']
        state = await repo.load_session(session)
        assert state['accounts']['A']['balance'] == 940
        assert state['accounts']['B']['balance'] == 10
        assert set(state['holds']) == {'2', '3'}
        assert state['capacity'] == {'2026-12-10T22': 2}
        assert len(state['history']) == 4
        await send(d, event('ANALYST_VERDICT', seq=5, sid=session, ref_seq=2, verdict='FRAUD'))
        await send(d, event('ANALYST_VERDICT', seq=6, sid=session, ref_seq=3, verdict='LEGIT'))
        replay = await asyncio.gather(*(send(d, e) for e in events.values()))
        assert replay == [originals[2], originals[3], originals[4]]
        await send(d, event('ANALYST_VERDICT', seq=7, sid=session, ref_seq=2, verdict='FRAUD'))
        state = await repo.load_session(session)
        assert state['accounts']['A']['balance'] == 970
        assert state['accounts']['B']['balance'] == 10
        assert all(hold['resolved'] for hold in state['holds'].values())
        assert state['capacity'] == {'2026-12-10T22': 2}
        assert [e['seq'] for e in state['history']] == list(range(1, 8))
        assert state['confirmed_fraud'] == ['B']
    finally:
        await d.close()


async def test_internal_available_plus_open_reservations_is_conserved_at_every_transition(repo):
    """For INTERNAL-only flows, available balances plus open held Taka stay 110.

    No external debit/credit is included in this invariant. LEGIT moves reserved
    value to the receiver; FRAUD moves it back to the sender exactly once.
    """
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    try:
        await send(d, begin_event(session, compiled(compiled_rule('HOLD'))))
        steps = [
            (transfer(session, 2, 30), {'A': 70, 'B': 10}, 30),
            (transfer(session, 3, 5, source='B', receiver='A'), {'A': 70, 'B': 5}, 35),
            (event('ANALYST_VERDICT', seq=4, sid=session, ref_seq=2, verdict='LEGIT'), {'A': 70, 'B': 35}, 5),
            (event('ANALYST_VERDICT', seq=5, sid=session, ref_seq=3, verdict='FRAUD'), {'A': 70, 'B': 40}, 0),
            (event('RULES_UPDATE', seq=6, sid=session, rules=compiled()), {'A': 70, 'B': 40}, 0),
            (transfer(session, 7, 10), {'A': 60, 'B': 50}, 0),
        ]
        for e, expected_available, expected_reserved in steps:
            await send(d, e)
            state = await repo.load_session(session)
            available = {account: row['balance'] for account, row in state['accounts'].items()}
            reserved = sum(hold['amount'] for hold in state['holds'].values() if not hold['resolved'])
            assert available == expected_available
            assert reserved == expected_reserved
            assert sum(available.values()) + reserved == 110
            assert all(value >= 0 for value in available.values())
    finally:
        await d.close()


async def test_restart_preserves_freeze_fraud_active_update_history_and_poststop_facts(repo):
    d = Dispatcher(repo, StubCompiler())
    session = sid()
    try:
        await send(d, begin_event(session, compiled(compiled_rule('HOLD'))))
        held_event = transfer(session, 2, 30)
        held = await send(d, held_event)
        await send(d, event('ANALYST_VERDICT', seq=3, sid=session, ref_seq=2, verdict='FRAUD'))
        await send(d, event('LOGIN', seq=4, sid=session, success=False))
        freeze = compiled_rule('DECLINE', id='Freeze', fact='counterparty.confirmed_fraud', op='eq', value=True,
                               stop=True, then={'decision': 'DECLINE', 'reason': 'MULE_ACTIVITY', 'freeze': True})
        later = compiled_rule('HOLD', id='Unreached', fact='f.failed_logins_45m', op='gte', value=99, priority=2)
        missing = compiled_rule('HOLD', id='Missing', fact='f.last_memo', op='eq', value='absent', priority=3)
        undefined = compiled_rule('DECLINE', id='Undefined', fact='__MISSING__', op='eq', value=10, priority=4)
        disabled = compiled_rule('HOLD', id='Disabled', fact='f.out_sum_90m', enabled=False, priority=5)
        artifact = compiled(freeze, later, missing, undefined, disabled)
        await send(d, event('RULES_UPDATE', seq=5, sid=session, rules=artifact))
        decline_event = transfer(session, 6, 20, internal=False)
        decline = await send(d, decline_event)
        assert decline.body['decision'] == 'DECLINE'
        assert decline.body['matched_rules'] == ['Freeze']
        assert decline.body['facts'] == {'counterparty.confirmed_fraud': True, 'f.failed_logins_45m': 1,
                                        'f.last_memo': None}
        assert decline.body['actions'] == [{'type': 'FREEZE', 'account_id': 'A'}]
        assert '__MISSING__' not in decline.body['facts'] and 'f.out_sum_90m' not in decline.body['facts']
        before_restart = await repo.load_session(session)
        await d.close()
        await repo.close()
        await repo.start()
        d = Dispatcher(repo, StubCompiler())
        await d.recover()
        assert await send(d, held_event) == held
        assert await send(d, decline_event) == decline
        assert await repo.load_session(session) == before_restart
        assert before_restart['compiled'] == artifact
        assert before_restart['confirmed_fraud'] == ['B']
        assert before_restart['holds']['2']['resolved'] is True
        assert before_restart['capacity'] == {'2026-12-10T22': 1}
        assert [e['seq'] for e in before_restart['history']] == [1, 2, 3, 4, 5, 6]
        credit = await send(d, event('SALARY_CREDIT', seq=7, sid=session, amount=15))
        assert credit.body['balance_after'] == 115
        # B is not frozen; its incoming INTERNAL destination can be frozen A.
        payment = await send(d, transfer(session, 8, 5, source='B', receiver='A'))
        assert payment.body['decision'] == 'APPROVE'
        assert payment.body['facts']['counterparty.confirmed_fraud'] is False
        frozen = await send(d, event('BILL_PAY', seq=9, sid=session, amount=1))
        assert frozen.body['reason_codes'] == ['ACCOUNT_FROZEN']
        state = await repo.load_session(session)
        assert {account: row['balance'] for account, row in state['accounts'].items()} == {'A': 120, 'B': 5}
        assert state['accounts']['A']['frozen'] is True
        assert state['accounts']['B']['frozen'] is False
        assert len(state['history']) == 9
        assert 'facts' not in frozen.body
    finally:
        await d.close()
