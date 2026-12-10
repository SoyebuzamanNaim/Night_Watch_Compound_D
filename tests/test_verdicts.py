import pytest

from app.ledger import apply_event
from tests.builders import compiled, compiled_rule, event
from tests.test_ledger import start


@pytest.mark.parametrize('verdict,final_sender', [('LEGIT', 70), ('FRAUD', 100)])
@pytest.mark.parametrize('internal', [True, False])
def test_hold_resolution_once(verdict, final_sender, internal):
    e = event('TRANSFER', rail='INTERNAL' if internal else 'NPSB')
    if internal:
        e['counterparty']['account_id'] = 'B'
    held = apply_event(start(compiled(compiled_rule())), e)
    assert held.body['decision'] == 'HOLD'
    assert held.state['accounts']['A']['balance'] == 70
    assert held.state['accounts']['B']['balance'] == 10
    t = apply_event(held.state, event('ANALYST_VERDICT', seq=3, verdict=verdict))
    assert t.body['decision'] == 'ACK'
    assert t.state['accounts']['A']['balance'] == final_sender
    assert t.state['accounts']['B']['balance'] == (40 if internal and verdict == 'LEGIT' else 10)
    assert t.state['holds']['2']['resolved'] is True
    again = apply_event(t.state, event('ANALYST_VERDICT', seq=4, verdict=verdict))
    assert again.state['accounts'] == t.state['accounts']
    assert again.state['capacity'] == t.state['capacity']
    assert again.state['confirmed_fraud'] == t.state['confirmed_fraud']


@pytest.mark.parametrize('decision,balance', [('APPROVE', 70), ('DECLINE', 100)])
def test_fraud_on_nonheld_transfer_confirms_payee_without_refund(decision, balance):
    t = apply_event(start(compiled(compiled_rule(decision))), event('TRANSFER'))
    t = apply_event(t.state, event('ANALYST_VERDICT', seq=3))
    assert t.state['accounts']['A']['balance'] == balance
    assert t.state['confirmed_fraud'] == ['X']
    probe = compiled(compiled_rule('DECLINE', fact='counterparty.confirmed_fraud', op='eq', value=True))
    updated = apply_event(t.state, event('RULES_UPDATE', seq=4), compiled=probe)
    later = apply_event(updated.state, event('TRANSFER', seq=5, amount=1))
    assert later.body['facts'] == {'counterparty.confirmed_fraud': True}
    assert later.body['decision'] == 'DECLINE'


@pytest.mark.parametrize('reference', [1, 5, 100])
def test_nonmoney_future_missing_reference_has_no_effect(reference):
    state = start()
    state['skipped'] = [[5, 7]]
    t = apply_event(state, event('ANALYST_VERDICT', seq=2, ref_seq=reference))
    assert t.state['accounts'] == state['accounts']
    assert t.state['confirmed_fraud'] == []
    assert t.body == {'decision': 'ACK', 'reason_codes': ['NONE'], 'matched_rules': [], 'actions': []}


def test_fraud_on_non_transfer_hold_does_not_invent_payee():
    held = apply_event(start(compiled(compiled_rule())), event('CARD_TXN'))
    t = apply_event(held.state, event('ANALYST_VERDICT', seq=3))
    assert t.state['accounts']['A']['balance'] == 100
    assert t.state['confirmed_fraud'] == []
