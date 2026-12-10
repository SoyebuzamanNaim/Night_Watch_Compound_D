from datetime import timedelta

import pytest

from app.features import compute_facts
from tests.test_feature_registry import NOW, current, sample, state

# Independently listed windows and expected metric. Current is TRANSFER, therefore
# it does not accidentally qualify for card/cash current-inclusive variants.
WINDOWS = [
    ('f.agents_90m', 'MFS_CASHOUT', 90, 'TRANSFER', 1),
    ('f.bills_20m', 'BILL_PAY', 20, 'TRANSFER', 1),
    ('f.card_30m', 'CARD_TXN', 30, 'CARD_TXN', 1),
    ('f.card_cnt_5m', 'CARD_TXN', 5, 'CARD_TXN', 1),
    ('f.card_count_10m', 'CARD_TXN', 10, 'CARD_TXN', 1),
    ('f.card_max_120m', 'CARD_TXN', 120, 'CARD_TXN', 50),
    ('f.card_max_30m', 'CARD_TXN', 30, 'CARD_TXN', 50),
    ('f.card_txn_15m', 'CARD_TXN', 15, 'CARD_TXN', 1),
    ('f.cash_count_60m', 'MFS_CASHOUT', 60, 'TRANSFER', 1),
    ('f.cash_max_45m', 'MFS_CASHOUT', 45, 'TRANSFER', 50),
    ('f.cashouts_10m', 'MFS_CASHOUT', 10, 'TRANSFER', 1),
    ('f.cp_senders_30m', 'TRANSFER', 30, 'TRANSFER', 2),
    ('f.cust_amt_60m', 'TRANSFER', 60, 'TRANSFER', 50),
    ('f.dev_big_60m', 'TRANSFER', 60, 'TRANSFER', 1),
    ('f.dev_fail_30m', 'LOGIN', 30, 'TRANSFER', 1),
    ('f.dev_people_60m', 'LOGIN', 60, 'TRANSFER', 1),
    ('f.devices_60m', 'LOGIN', 60, 'TRANSFER', 1),
    ('f.failed_25m', 'LOGIN', 25, 'TRANSFER', 1),
    ('f.failed_logins_20m', 'LOGIN', 20, 'TRANSFER', 1),
    ('f.failed_logins_30m', 'LOGIN', 30, 'TRANSFER', 1),
    ('f.failed_logins_45m', 'LOGIN', 45, 'TRANSFER', 1),
    ('f.failed_logins_60m', 'LOGIN', 60, 'TRANSFER', 1),
    ('f.out_cnt_60m', 'BILL_PAY', 60, 'TRANSFER', 1),
    ('f.out_count_10m', 'BILL_PAY', 10, 'TRANSFER', 1),
    ('f.out_count_15m', 'BILL_PAY', 15, 'TRANSFER', 1),
    ('f.out_count_20m', 'BILL_PAY', 20, 'TRANSFER', 1),
    ('f.out_count_25m', 'BILL_PAY', 25, 'TRANSFER', 1),
    ('f.out_count_30m', 'BILL_PAY', 30, 'TRANSFER', 1),
    ('f.out_new_sum_90m', 'TRANSFER', 90, 'TRANSFER', 50),
    ('f.out_sum_30m_inc', 'BILL_PAY', 30, 'TRANSFER', 80),
    ('f.out_sum_15m', 'BILL_PAY', 15, 'TRANSFER', 50),
    ('f.out_sum_30m', 'BILL_PAY', 30, 'TRANSFER', 50),
    ('f.out_sum_60m', 'BILL_PAY', 60, 'TRANSFER', 50),
    ('f.out_sum_90m', 'BILL_PAY', 90, 'TRANSFER', 50),
    ('f.payers_60m', 'TRANSFER', 60, 'TRANSFER', 1),
    ('f.senders_15m', 'TRANSFER', 15, 'TRANSFER', 2),
    ('f.senders_to_cp_60m', 'TRANSFER', 60, 'TRANSFER', 2),
    ('f.small_card_10m', 'CARD_TXN', 10, 'CARD_TXN', 1),
    ('f.tr_max_60m', 'TRANSFER', 60, 'TRANSFER', 50),
]


@pytest.mark.parametrize('name,kind,minutes,current_kind,expected', WINDOWS)
def test_every_window_inclusive_and_one_second_outside(name, kind, minutes, current_kind, expected):
    e = current(current_kind)
    previous = sample(kind, amount=10000 if name == 'f.dev_big_60m' else 50)
    if kind == 'TRANSFER' and name in {'f.cp_senders_30m', 'f.senders_15m', 'f.senders_to_cp_60m'}:
        previous['account_id'] = 'B'
    previous['ts'] = (NOW - timedelta(minutes=minutes)).isoformat()
    assert compute_facts(e, state([previous]), {name})[name] == expected
    previous['ts'] = (NOW - timedelta(minutes=minutes, seconds=1)).isoformat()
    assert compute_facts(e, state([previous]), {name}) == compute_facts(e, state([]), {name})
    # received_at cannot pull an event into or push it out of the window.
    previous['received_at'] = NOW.isoformat()
    assert compute_facts(e, state([previous]), {name}) == compute_facts(e, state([]), {name})


def test_current_inclusive_and_exclusive_card_metrics():
    e = current('CARD_TXN')
    assert compute_facts(e, state([]), {'f.card_max_120m', 'f.card_max_30m', 'f.card_30m'}) == {
        'f.card_max_120m': 30, 'f.card_max_30m': None, 'f.card_30m': 0}


@pytest.mark.parametrize('value', [None, 'ABSENT'])
def test_latest_transfer_missing_memo_does_not_fall_back(value):
    older = sample('TRANSFER', memo='older')
    latest = sample('TRANSFER', seq=2, memo=value)
    if value == 'ABSENT':
        del latest['memo']
    assert compute_facts(current(), state([older, latest]), {'f.last_memo', 'f.last_out_memo'}) == {
        'f.last_memo': None, 'f.last_out_memo': None}


def test_latest_is_sequence_order_and_minutes_floor():
    earlier = sample('SIM_SWAP')
    assert (NOW - __import__('datetime').datetime.fromisoformat(earlier['ts'])).seconds == 119
    assert compute_facts(current(), state([earlier]), {'f.mins_since_sim_swap'}) == {'f.mins_since_sim_swap': 1}
    older = sample('TRANSFER', memo='old', seq=1)
    latest = sample('TRANSFER', memo='', seq=2)
    assert compute_facts(current(), state([latest, older]), {'f.last_memo'}) == {'f.last_memo': ''}


def test_calendar_days_and_big_integer_percentage():
    e = current()
    e['ts'] = '2026-12-11T00:01:00+06:00'
    e['counterparty']['first_seen'] = '2026-12-10'
    e['amount'] = 9007199254740993
    e['customer']['avg_monthly_out'] = 0
    assert compute_facts(e, state([]), {'counterparty.first_seen_days', 'txn.amount_pct_of_monthly_avg'}) == {
        'counterparty.first_seen_days': 1, 'txn.amount_pct_of_monthly_avg': 900719925474099300}
    previous = sample('TRANSFER', amount=9007199254740993)
    assert compute_facts(current(), state([previous]), {'f.out_sum_90m'})['f.out_sum_90m'] == 9007199254740993


def test_exact_filters_and_group_isolation():
    cash = sample('MFS_CASHOUT', device_id='D', amount=20000)
    # A3: MFS cashout has no documented device_id; extra cannot be a feature key.
    login = sample('LOGIN', seq=2, success=True)
    bad_typed = sample('LOGIN', seq=3, success=0)
    other = sample('TRANSFER', seq=4, amount=20000, device_id='different')
    assert compute_facts(current(), state([cash, login, bad_typed, other]), {'f.dev_big_60m', 'f.dev_fail_30m'}) == {
        'f.dev_big_60m': 0, 'f.dev_fail_30m': 0}
    bill = sample('BILL_PAY', account_id='other')
    assert compute_facts(current(), state([bill]), {'f.out_count_10m'})['f.out_count_10m'] == 0
    card = sample('CARD_TXN', card_id='other')
    assert compute_facts(current('CARD_TXN'), state([card]), {'f.card_30m'})['f.card_30m'] == 0


def test_distinct_preserves_json_types_and_skips_missing():
    # Literal catalog type-distinction semantics independently checked even though
    # ordinary valid agent ids are strings at the HTTP boundary.
    history = [sample('MFS_CASHOUT', seq=1, agent_id=True), sample('MFS_CASHOUT', seq=2, agent_id=1),
               sample('MFS_CASHOUT', seq=3, agent_id='1'), sample('MFS_CASHOUT', seq=4, agent_id=None)]
    assert compute_facts(current(), state(history), {'f.agents_90m'})['f.agents_90m'] == 3
    history[0]['account_id'] = True
    e = current()
    e['account_id'] = 1
    assert compute_facts(e, state(history), {'f.agents_90m'})['f.agents_90m'] == 0


def test_beneficiary_requires_both_keys_and_selects_latest():
    matching = sample('BENEFICIARY_ADD')
    wrong_customer = sample('BENEFICIARY_ADD', seq=2)
    wrong_customer['customer']['id'] = 'OTHER'
    wrong_payee = sample('BENEFICIARY_ADD', seq=3)
    wrong_payee['beneficiary']['account_id'] = 'OTHER'
    e = current()
    assert compute_facts(e, state([matching, wrong_customer, wrong_payee]), {'counterparty.mins_since_beneficiary_add'}) == {
        'counterparty.mins_since_beneficiary_add': 1}
    assert compute_facts(e, state([wrong_customer, wrong_payee]), {'counterparty.mins_since_beneficiary_add'}) == {
        'counterparty.mins_since_beneficiary_add': None}
