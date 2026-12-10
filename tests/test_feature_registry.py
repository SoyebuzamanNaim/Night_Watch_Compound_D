"""Hand-reasoned feature cases, independent of production registry calculations."""
from copy import deepcopy
from datetime import datetime, timedelta

import pytest

from app.features import BUILTINS, EVENT_FIELDS, FEATURES, compute_facts
from tests.builders import event

NOW = datetime.fromisoformat('2026-12-10T23:30:00+06:00')


def sample(kind, seq=1, **kwargs):
    e = event(kind, seq=seq, **kwargs)
    e['ts'] = (NOW - timedelta(seconds=120 - seq)).isoformat()
    e['received_at'] = e['ts']
    return e


def current(kind='TRANSFER'):
    e = event(kind, seq=100)
    e['ts'] = NOW.isoformat()
    e['received_at'] = e['ts']
    return e


def state(history):
    return {'history': history, 'accounts': {'A': {'balance': 123}}, 'confirmed_fraud': []}


# Each row states the definition's expected result, empty-history result and key.
# All histories are explicitly constructed below; no oracle reads production code.
CASES = [
    ('f.agents_90m', 'MFS_CASHOUT', 'cash', 2, 1, 'account_id'),
    ('f.bills_20m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.card_30m', 'CARD_TXN', 'card', 1, 0, 'card_id'),
    ('f.card_cnt_5m', 'CARD_TXN', 'card', 1, 0, 'card_id'),
    ('f.card_count_10m', 'CARD_TXN', 'card', 1, 0, 'card_id'),
    ('f.card_max_120m', 'CARD_TXN', 'card', 50, 30, 'card_id'),
    ('f.card_max_30m', 'CARD_TXN', 'card', 50, None, 'card_id'),
    ('f.card_txn_15m', 'CARD_TXN', 'card', 1, 0, 'card_id'),
    ('f.cash_count_60m', 'TRANSFER', 'cash', 1, 0, 'customer.id'),
    ('f.cash_max_45m', 'TRANSFER', 'cash', 20, None, 'account_id'),
    ('f.cashouts_10m', 'TRANSFER', 'cash', 1, 0, 'account_id'),
    ('f.cp_senders_30m', 'TRANSFER', 'other_sender', 2, 1, 'counterparty.account_id'),
    ('f.cust_amt_60m', 'TRANSFER', 'customer_amount', 20, 0, 'customer.id'),
    ('f.dev_big_60m', 'TRANSFER', 'big', 1, 0, 'device_id'),
    ('f.dev_fail_30m', 'TRANSFER', 'login', 1, 0, 'device_id'),
    ('f.dev_people_60m', 'TRANSFER', 'people', 2, 0, 'device_id'),
    ('f.devices_60m', 'TRANSFER', 'devices', 2, 0, 'customer.id'),
    ('f.failed_25m', 'TRANSFER', 'login', 1, 0, 'customer.id'),
    ('f.failed_logins_20m', 'TRANSFER', 'login', 1, 0, 'customer.id'),
    ('f.failed_logins_30m', 'TRANSFER', 'login', 1, 0, 'customer.id'),
    ('f.failed_logins_45m', 'TRANSFER', 'login', 1, 0, 'customer.id'),
    ('f.failed_logins_60m', 'TRANSFER', 'login', 1, 0, 'customer.id'),
    ('f.last_memo', 'TRANSFER', 'transfer', 'memo old', None, 'account_id'),
    ('f.last_out_memo', 'TRANSFER', 'cash', 'cash old', None, 'account_id'),
    ('f.last_reset_method', 'TRANSFER', 'reset', 'CALL_CENTER', None, 'customer.id'),
    ('f.mins_since_device_change', 'TRANSFER', 'device', 1, None, 'customer.id'),
    ('f.mins_since_fail', 'TRANSFER', 'login', 1, None, 'customer.id'),
    ('f.mins_since_login', 'TRANSFER', 'login_success', 1, None, 'customer.id'),
    ('f.mins_since_out', 'TRANSFER', 'bill', 1, None, 'account_id'),
    ('f.mins_since_reset', 'TRANSFER', 'reset', 1, None, 'customer.id'),
    ('f.mins_since_sim_swap', 'TRANSFER', 'sim', 1, None, 'customer.id'),
    ('f.new_device', 'TRANSFER', 'device', 'NEW_DEVICE', None, 'customer.id'),
    ('f.out_cnt_60m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.out_count_10m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.out_count_15m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.out_count_20m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.out_count_25m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.out_count_30m', 'TRANSFER', 'bill', 1, 0, 'account_id'),
    ('f.out_new_sum_90m', 'TRANSFER', 'transfer', 20, 0, 'account_id'),
    ('f.out_sum_30m_inc', 'TRANSFER', 'bill', 50, 30, 'account_id'),
    ('f.out_sum_15m', 'TRANSFER', 'bill', 20, 0, 'account_id'),
    ('f.out_sum_30m', 'TRANSFER', 'bill', 20, 0, 'account_id'),
    ('f.out_sum_60m', 'TRANSFER', 'bill', 20, 0, 'account_id'),
    ('f.out_sum_90m', 'TRANSFER', 'bill', 20, 0, 'account_id'),
    ('f.payers_60m', 'TRANSFER', 'other_sender', 1, 0, 'counterparty.account_id'),
    ('f.senders_15m', 'TRANSFER', 'other_sender', 2, 1, 'counterparty.account_id'),
    ('f.senders_to_cp_60m', 'TRANSFER', 'other_sender', 2, 1, 'counterparty.account_id'),
    ('f.small_card_10m', 'CARD_TXN', 'card', 1, 0, 'card_id'),
    ('f.tr_max_60m', 'TRANSFER', 'transfer', 20, None, 'account_id'),
]


def histories():
    other = sample('TRANSFER', amount=20, account_id='B')
    other_person = sample('TRANSFER', seq=2, amount=20)
    other_person['customer']['id'] = 'C2'
    return {
        'cash': [sample('MFS_CASHOUT', amount=20, agent_id='Previous', memo='cash old')],
        'bill': [sample('BILL_PAY', amount=20)],
        'card': [sample('CARD_TXN', amount=50)],
        'other_sender': [other],
        'customer_amount': [sample('TRANSFER', amount=20), sample('LOGIN', seq=2, amount=999)],
        'big': [sample('TRANSFER', amount=10000), sample('TRANSFER', seq=2, amount=9999)],
        'login': [sample('LOGIN', success=False)],
        'login_success': [sample('LOGIN', success=True)],
        'people': [sample('LOGIN'), other_person],
        'devices': [sample('LOGIN', device_id='D1'), sample('LOGIN', seq=2, device_id='D2')],
        'transfer': [sample('TRANSFER', amount=20, memo='memo old')],
        'reset': [sample('PASSWORD_RESET', method='CALL_CENTER')],
        'device': [sample('DEVICE_CHANGE', new_device_id='NEW_DEVICE')],
        'sim': [sample('SIM_SWAP')],
    }


def test_exact_registry_coverage():
    assert len(CASES) == 49
    assert {case[0] for case in CASES} == set(FEATURES)
    assert len(BUILTINS) == 8
    assert len(EVENT_FIELDS) == 36
    assert {name for name, row in FEATURES.items() if row['include_current_event']} == {
        'f.agents_90m', 'f.card_max_120m', 'f.cp_senders_30m', 'f.out_sum_30m_inc',
        'f.senders_15m', 'f.senders_to_cp_60m'}


@pytest.mark.parametrize('name,kind,prior,expected,empty,key', CASES, ids=[row[0] for row in CASES])
def test_every_feature_positive_empty_and_missing(name, kind, prior, expected, empty, key):
    e = current(kind)
    history = histories()[prior]
    assert compute_facts(e, state(history), {name}) == {name: expected}
    assert compute_facts(e, state([]), {name}) == {name: empty}
    missing = deepcopy(e)
    owner = missing
    parts = key.split('.')
    for part in parts[:-1]:
        owner = owner[part]
    del owner[parts[-1]]
    assert compute_facts(missing, state(history), {name}) == {name: None}
    owner[parts[-1]] = None
    assert compute_facts(missing, state(history), {name}) == {name: None}


def test_all_builtins_and_nonapplicable_values():
    e = current()
    e['counterparty']['first_seen'] = '2026-12-09'
    add = sample('BENEFICIARY_ADD')
    s = state([add])
    s['confirmed_fraud'] = ['X']
    facts = compute_facts(e, s, BUILTINS)
    assert facts == {
        'account.balance': 123, 'txn.hour': 23, 'txn.geo_is_home': True,
        'txn.amount_pct_of_monthly_avg': 30, 'counterparty.is_new': False,
        'counterparty.first_seen_days': 1, 'counterparty.confirmed_fraud': True,
        'counterparty.mins_since_beneficiary_add': 1,
    }
    assert compute_facts(current('SALARY_CREDIT'), s, BUILTINS) == dict.fromkeys(BUILTINS)
    assert compute_facts(current('BILL_PAY'), s, {'txn.geo_is_home'}) == {'txn.geo_is_home': None}
    e['counterparty']['first_seen'] = None
    s['confirmed_fraud'] = []
    assert compute_facts(e, s, {'counterparty.is_new', 'counterparty.first_seen_days', 'counterparty.confirmed_fraud'}) == {
        'counterparty.is_new': True, 'counterparty.first_seen_days': None, 'counterparty.confirmed_fraud': False}
