from app.ledger import apply_event
from tests.builders import compiled, compiled_rule, event
from tests.test_ledger import start


def at(e, ts):
    return dict(e, ts=ts, received_at=ts)


def test_capacity_oracle_resolution_never_restores_capacity_and_date_hour_rollover():
    state = start(compiled(compiled_rule()))
    state['config']['hold_capacity_per_hour'] = 1
    first = apply_event(state, at(event(amount=30), '2026-12-10T23:10:00+06:00'))
    assert first.body['decision'] == 'HOLD' and first.body['balance_after'] == 70
    second = apply_event(first.state, at(event(seq=3, amount=20), '2026-12-10T23:20:00+06:00'))
    assert second.body['decision'] == 'APPROVE' and second.body['balance_after'] == 50
    assert second.body['reason_codes'] == ['HOLD_CAPACITY_EXCEEDED']
    assert second.body['matched_rules'] == ['R']
    resolved = apply_event(second.state, at(event('ANALYST_VERDICT', seq=4), '2026-12-10T23:25:00+06:00'))
    assert resolved.state['accounts']['A']['balance'] == 80
    third = apply_event(resolved.state, at(event(seq=5, amount=5), '2026-12-10T23:30:00+06:00'))
    assert third.body['decision'] == 'APPROVE' and third.body['balance_after'] == 75
    fourth = apply_event(third.state, at(event(seq=6, amount=5), '2026-12-11T00:01:00+06:00'))
    assert fourth.body['decision'] == 'HOLD' and fourth.body['balance_after'] == 70
    assert fourth.state['capacity'] == {'2026-12-10T23': 1, '2026-12-11T00': 1}
    assert 'capacity' in second.body['explanation']


def test_zero_capacity_override_and_final_decline_consumes_none():
    state = start(compiled(compiled_rule()))
    state['config']['hold_capacity_per_hour'] = 0
    t = apply_event(state, event())
    assert t.body['decision'] == 'APPROVE'
    assert t.state['capacity'] == {} and t.state['holds'] == {}
    decline = apply_event(start(compiled(compiled_rule('DECLINE'))), event())
    assert decline.state['capacity'] == {} and decline.state['holds'] == {}
