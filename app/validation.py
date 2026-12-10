"""Strict wire validation; no side effects and no coercion."""
import json
import re
from copy import deepcopy
from datetime import date, datetime

from app.models import APIError

ENVELOPE = {'session_id': str, 'seq': int, 'type': str, 'ts': str, 'received_at': str}
CUSTOMER = {'id': str, 'segment': str, 'age_band': str, 'account_age_days': int,
            'last_active_days': int, 'avg_monthly_out': int, 'home_geo': str}
SHAPES = {
    'SESSION_START': {'config': dict}, 'SESSION_END': {}, 'RULES_UPDATE': {'rules': dict},
    'LOGIN': {'customer': dict, 'device_id': str, 'geo': str, 'success': bool},
    'DEVICE_CHANGE': {'customer': dict, 'old_device_id': str, 'new_device_id': str},
    'SIM_SWAP': {'customer': dict}, 'PASSWORD_RESET': {'customer': dict, 'device_id': str, 'method': str},
    'BENEFICIARY_ADD': {'customer': dict, 'beneficiary': dict},
    'TRANSFER': {'customer': dict, 'account_id': str, 'amount': int, 'rail': str, 'device_id': str, 'geo': str, 'counterparty': dict},
    'MFS_CASHOUT': {'customer': dict, 'account_id': str, 'amount': int, 'agent_id': str, 'geo': str},
    'CARD_TXN': {'customer': dict, 'account_id': str, 'amount': int, 'card_id': str, 'merchant': dict, 'entry_mode': str},
    'BILL_PAY': {'customer': dict, 'account_id': str, 'amount': int, 'biller_category': str},
    'SALARY_CREDIT': {'customer': dict, 'account_id': str, 'amount': int, 'source': str},
    'REMITTANCE_IN': {'customer': dict, 'account_id': str, 'amount': int, 'source_country': str},
    'ANALYST_VERDICT': {'ref_seq': int, 'verdict': str},
}
OUTGOING = {'TRANSFER', 'MFS_CASHOUT', 'CARD_TXN', 'BILL_PAY'}
INCOMING = {'SALARY_CREDIT', 'REMITTANCE_IN'}
MONEY = OUTGOING | INCOMING
BLOCKS = {'customer': CUSTOMER, 'beneficiary': {'account_id': str, 'bank': str, 'name': str},
          'counterparty': {'account_id': str, 'bank': str, 'name': str},
          'merchant': {'id': str, 'category': str, 'country': str}}
STAMP = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+06:00$')
DAY = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def invalid():
    raise APIError(400, 'INVALID_FIELD')


def reject_constant(value):
    raise ValueError('Non-JSON constant')


def parse_json(body):
    try:
        raw = json.loads(body, parse_constant=reject_constant)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise APIError(400, 'MALFORMED_JSON') from None
    if type(raw) is not dict:
        raise APIError(400, 'MALFORMED_JSON')
    return raw


def required(obj, shape):
    for key, kind in shape.items():
        if key not in obj or obj[key] is None:
            raise APIError(400, 'MISSING_FIELD')
        if type(obj[key]) is not kind:
            invalid()


def timestamp(value):
    if type(value) is not str or not STAMP.fullmatch(value):
        invalid()
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        invalid()


def validate_event(raw):
    if type(raw) is not dict:
        raise APIError(400, 'MALFORMED_JSON')
    required(raw, ENVELOPE)
    if raw['seq'] < 1:
        invalid()
    if raw['type'] not in SHAPES:
        raise APIError(400, 'UNKNOWN_TYPE')
    if timestamp(raw['received_at']) < timestamp(raw['ts']):
        invalid()
    kind = raw['type']
    required(raw, SHAPES[kind])
    for name, shape in BLOCKS.items():
        if name in SHAPES[kind]:
            required(raw[name], shape)
    if 'customer' in SHAPES[kind]:
        c = raw['customer']
        if c['segment'] not in {'STUDENT', 'SALARIED', 'BUSINESS', 'ELDERLY', 'EXPAT_FAMILY', 'GENERAL'}:
            invalid()
        if c['age_band'] not in {'18-25', '26-35', '36-45', '46-59', '60+'}:
            invalid()
        if any(c[k] < 0 for k in ('account_age_days', 'last_active_days', 'avg_monthly_out')):
            invalid()
    if kind in MONEY and raw['amount'] <= 0:
        invalid()
    if kind in {'TRANSFER', 'MFS_CASHOUT'} and 'memo' in raw and raw['memo'] is not None and type(raw['memo']) is not str:
        invalid()
    if kind == 'TRANSFER':
        if raw['rail'] not in {'NPSB', 'BEFTN', 'RTGS', 'INTERNAL'}:
            invalid()
        cp = raw['counterparty']
        if 'first_seen' not in cp:
            raise APIError(400, 'MISSING_FIELD')
        if cp['first_seen'] is not None:
            if type(cp['first_seen']) is not str or not DAY.fullmatch(cp['first_seen']):
                invalid()
            try:
                date.fromisoformat(cp['first_seen'])
            except ValueError:
                invalid()
    if kind == 'CARD_TXN' and raw['entry_mode'] not in {'ONLINE', 'POS'}:
        invalid()
    if kind == 'ANALYST_VERDICT' and (raw['verdict'] not in {'FRAUD', 'LEGIT'} or raw['ref_seq'] < 1):
        invalid()
    if kind == 'SESSION_START':
        if raw['seq'] != 1:
            invalid()
        c = raw['config']
        required(c, {'night_start': str, 'night_end': str, 'hold_capacity_per_hour': int,
                     'gap_timeout_ms': int, 'accounts': list, 'rules': dict})
        if timestamp(c['night_end']) < timestamp(c['night_start']) or c['hold_capacity_per_hour'] < 0 or c['gap_timeout_ms'] <= 0:
            invalid()
        ids = set()
        for account in c['accounts']:
            if type(account) is not dict:
                invalid()
            required(account, {'account_id': str, 'customer_id': str, 'balance': int})
            if account['balance'] < 0 or account['account_id'] in ids:
                invalid()
            ids.add(account['account_id'])
    return deepcopy(raw)


def validate_references(event, state):
    if event['type'] == 'SESSION_START':
        return
    if state is None:
        raise APIError(400, 'UNKNOWN_SESSION')
    if event['type'] in MONEY:
        accounts = state['accounts']
        if event['account_id'] not in accounts:
            raise APIError(400, 'UNKNOWN_ACCOUNT')
        if event['type'] == 'TRANSFER' and event['rail'] == 'INTERNAL':
            if event['counterparty']['account_id'] not in accounts:
                raise APIError(400, 'UNKNOWN_ACCOUNT')


def business_event(event):
    """A3: ignored transport extras cannot create undocumented facts/history measurements."""
    allowed = ENVELOPE.keys() | SHAPES[event['type']].keys()
    if event['type'] in {'TRANSFER', 'MFS_CASHOUT'}:
        allowed |= {'memo'}
    projected = {k: deepcopy(v) for k, v in event.items() if k in allowed}
    for name, shape in BLOCKS.items():
        if name in projected:
            keys = shape.keys() | ({'first_seen'} if name == 'counterparty' else set())
            projected[name] = {k: v for k, v in projected[name].items() if k in keys}
    return projected
