from copy import deepcopy

import pytest

from app.ledger import apply_event, initial_state
from tests.builders import compiled, compiled_rule, event


def start(rules=None, balance=100):
    e = event('SESSION_START', seq=1)
    e['config']['accounts'][0]['balance'] = balance
    return apply_event(None, e, compiled=rules or compiled()).state


@pytest.mark.parametrize('amount,decision,balance,reason', [(60, 'APPROVE', 40, 'NONE'),
                                                          (101, 'DECLINE', 100, 'INSUFFICIENT_FUNDS')])
def test_financial_oracles(amount, decision, balance, reason):
    state = start()
    before = deepcopy(state)
    transition = apply_event(state, event(amount=amount))
    assert state == before
    assert transition.body['decision'] == decision
    assert transition.body['balance_after'] == balance
    assert transition.body['reason_codes'] == [reason]
    assert transition.state['next_seq'] == 3
    assert len(transition.state['history']) == 2
    assert type(transition.body['balance_after']) is int
    assert transition.body['explanation']


def test_internal_approved_transfer():
    state = start()
    e = event('TRANSFER', rail='INTERNAL')
    e['counterparty']['account_id'] = 'B'
    t = apply_event(state, e)
    assert t.body['balance_after'] == 70
    assert t.state['accounts']['B']['balance'] == 40
    assert sum(a['balance'] for a in t.state['accounts'].values()) == 110


def test_no_overspending_sequenced_withdrawals():
    t = apply_event(start(), event(amount=60))
    t2 = apply_event(t.state, event(seq=3, amount=60))
    assert t2.body['decision'] == 'DECLINE'
    assert t2.body['reason_codes'] == ['INSUFFICIENT_FUNDS']
    assert t2.body['balance_after'] == 40


def test_frozen_outgoing_then_credit_and_no_rules_on_bypasses():
    freeze = compiled_rule('DECLINE', then={'decision': 'DECLINE', 'reason': 'ACCOUNT_TAKEOVER', 'freeze': True})
    t = apply_event(start(compiled(freeze)), event(amount=30))
    assert t.body['balance_after'] == 100
    assert t.body['actions'] == [{'type': 'FREEZE', 'account_id': 'A'}]
    t2 = apply_event(t.state, event(seq=3, amount=20))
    assert t2.body['reason_codes'] == ['ACCOUNT_FROZEN']
    assert t2.body['matched_rules'] == []
    assert t2.body['actions'] == []
    assert 'facts' not in t2.body
    credit = apply_event(t2.state, event('SALARY_CREDIT', seq=4, amount=15))
    assert credit.body['decision'] == 'APPROVE'
    assert credit.body['balance_after'] == 115
    assert credit.state['accounts']['A']['frozen']
    assert 'facts' not in credit.body


def test_default_decline_cannot_freeze_without_matched_decline():
    t = apply_event(start(compiled(decision='DECLINE')), event())
    assert t.body['decision'] == 'DECLINE'
    assert t.body['actions'] == []
    assert not t.state['accounts']['A']['frozen']


def test_all_enabled_facts_after_stop_and_history_of_early_decline():
    rules = compiled(compiled_rule('DECLINE', id='a', stop=True),
                     compiled_rule(id='b', fact='f.out_count_10m'),
                     compiled_rule(id='c', fact='f.last_memo', enabled=False))
    state = start(rules)
    t = apply_event(state, event(amount=101))
    assert 'facts' not in t.body
    next_t = apply_event(t.state, event(seq=3, amount=1))
    assert next_t.body['facts'] == {'f.out_count_10m': 1}
    assert next_t.body['matched_rules'] == ['a']
    assert 'a' in next_t.body['explanation']
    assert 'f.out_count_10m' in next_t.body['explanation']


def test_exact_large_integer_money():
    big = 10**80 + 7
    t = apply_event(start(balance=big), event(amount=1))
    assert t.body['balance_after'] == 10**80 + 6
    t = apply_event(t.state, event('REMITTANCE_IN', seq=3, amount=10**80))
    assert t.body['balance_after'] == 2 * 10**80 + 6


@pytest.mark.parametrize('kind', ['LOGIN', 'DEVICE_CHANGE', 'SIM_SWAP', 'PASSWORD_RESET', 'BENEFICIARY_ADD', 'SESSION_END'])
def test_plain_nonmoney_ack(kind):
    t = apply_event(start(), event(kind))
    assert t.body == {'decision': 'ACK', 'reason_codes': ['NONE'], 'matched_rules': [], 'actions': []}
    assert t.state['history'][-1]['type'] == kind
    assert t.state['ended'] is (kind == 'SESSION_END')


def test_two_sessions_identifiers_do_not_share_mutable_state():
    rules = compiled(compiled_rule())
    one, two = start(rules), start(rules, balance=200)
    t = apply_event(one, event('TRANSFER'))
    t = apply_event(t.state, event('ANALYST_VERDICT', seq=3))
    assert t.state['confirmed_fraud'] == ['X']
    assert two['confirmed_fraud'] == []
    assert two['holds'] == {}
    assert two['capacity'] == {}
    assert len(two['history']) == 1
    assert two['accounts']['A']['balance'] == 200
    assert not two['accounts']['A']['frozen']


def test_reject_out_of_order_pure_transition_and_never_mutate_source():
    state = start()
    with pytest.raises(ValueError, match='ordered'):
        apply_event(state, event(seq=3))
    assert state['next_seq'] == 2
    assert initial_state(event('SESSION_START', seq=1))['next_seq'] == 1
