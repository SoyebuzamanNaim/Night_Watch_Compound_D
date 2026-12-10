from copy import deepcopy
from datetime import datetime, timedelta

CUSTOMER = {'id': 'C', 'segment': 'GENERAL', 'age_band': '26-35', 'account_age_days': 100,
            'last_active_days': 1, 'avg_monthly_out': 100, 'home_geo': 'Dhaka'}
DEFAULT = {'version': 'v1', 'default': {'decision': 'APPROVE', 'reason': 'NONE'}, 'rules': []}


def event(kind='BILL_PAY', seq=2, sid='test', **kwargs):
    ts = (datetime.fromisoformat('2026-12-10T22:00:00+06:00') + timedelta(seconds=seq)).isoformat()
    e = {'session_id': sid, 'seq': seq, 'type': kind, 'ts': ts, 'received_at': ts}
    if kind in {'LOGIN', 'DEVICE_CHANGE', 'SIM_SWAP', 'PASSWORD_RESET', 'BENEFICIARY_ADD', 'TRANSFER',
                'MFS_CASHOUT', 'CARD_TXN', 'BILL_PAY', 'SALARY_CREDIT', 'REMITTANCE_IN'}:
        e['customer'] = deepcopy(CUSTOMER)
    if kind in {'TRANSFER', 'MFS_CASHOUT', 'CARD_TXN', 'BILL_PAY', 'SALARY_CREDIT', 'REMITTANCE_IN'}:
        e.update(account_id='A', amount=30)
    shapes = {
        'SESSION_START': {'config': {'night_start': ts, 'night_end': '2026-12-11T04:00:00+06:00',
                          'hold_capacity_per_hour': 5, 'gap_timeout_ms': 1500,
                          'accounts': [{'account_id': 'A', 'customer_id': 'C', 'balance': 100},
                                       {'account_id': 'B', 'customer_id': 'C2', 'balance': 10}], 'rules': deepcopy(DEFAULT)}},
        'RULES_UPDATE': {'rules': deepcopy(DEFAULT)},
        'LOGIN': {'device_id': 'D', 'geo': 'Dhaka', 'success': False},
        'DEVICE_CHANGE': {'old_device_id': 'D0', 'new_device_id': 'D'},
        'PASSWORD_RESET': {'device_id': 'D', 'method': 'SMS_OTP'},
        'BENEFICIARY_ADD': {'beneficiary': {'account_id': 'X', 'bank': 'Bank', 'name': 'Person'}},
        'TRANSFER': {'rail': 'NPSB', 'device_id': 'D', 'geo': 'Dhaka',
                     'counterparty': {'account_id': 'X', 'bank': 'Bank', 'name': 'Person', 'first_seen': None}},
        'MFS_CASHOUT': {'agent_id': 'Agent', 'geo': 'Dhaka'},
        'CARD_TXN': {'card_id': 'Card', 'merchant': {'id': 'M', 'category': 'GROCERY', 'country': 'BD'}, 'entry_mode': 'ONLINE'},
        'BILL_PAY': {'biller_category': 'ELECTRICITY'}, 'SALARY_CREDIT': {'source': 'Employer'},
        'REMITTANCE_IN': {'source_country': 'MY'}, 'ANALYST_VERDICT': {'ref_seq': 2, 'verdict': 'FRAUD'},
    }
    e.update(shapes.get(kind, {}))
    e.update(kwargs)
    return e


def compiled_rule(decision='HOLD', fact='event.amount', op='gt', value=0, **kwargs):
    r = {'id': 'R', 'priority': 1, 'enabled': True, 'text': '', 'when': {'fact': fact, 'op': op, 'value': value},
         'then': {'decision': decision, 'reason': 'ACCOUNT_TAKEOVER', 'freeze': False}, 'stop': False}
    r.update(kwargs)
    return r


def compiled(*rules, decision='APPROVE', reason='NONE'):
    return {'version': 'v1', 'default': {'decision': decision, 'reason': reason}, 'rules': list(rules)}
