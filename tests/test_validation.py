from copy import deepcopy

import pytest

from app.db import canonical
from app.models import APIError
from app.validation import SHAPES, business_event, parse_json, validate_event, validate_references
from tests.builders import event


@pytest.mark.parametrize('kind', SHAPES)
def test_all_event_shapes(kind):
    e = event(kind, seq=1 if kind == 'SESSION_START' else 2)
    assert validate_event(e) == e


@pytest.mark.parametrize('raw', ['{', '[]', 'null', 'true', '1', '"x"', '{"x":NaN}', b'\xff'])
def test_malformed_json(raw):
    with pytest.raises(APIError) as err:
        parse_json(raw)
    assert (err.value.status, err.value.code) == (400, 'MALFORMED_JSON')


@pytest.mark.parametrize('key,value,code', [
    ('amount', True, 'INVALID_FIELD'), ('amount', 0, 'INVALID_FIELD'), ('amount', -1, 'INVALID_FIELD'),
    ('amount', '30', 'INVALID_FIELD'), ('amount', 1.5, 'INVALID_FIELD'), ('amount', None, 'MISSING_FIELD'),
    ('seq', True, 'INVALID_FIELD'), ('seq', 0, 'INVALID_FIELD'), ('seq', '2', 'INVALID_FIELD'),
    ('type', 'UNKNOWN', 'UNKNOWN_TYPE'), ('type', 3, 'INVALID_FIELD'),
    ('ts', '2026-02-30T23:00:00+06:00', 'INVALID_FIELD'), ('ts', '2026-12-10T22:00:02Z', 'INVALID_FIELD'),
    ('ts', '2026-12-10T22:00:02.0+06:00', 'INVALID_FIELD'),
    ('received_at', '2026-12-10T21:00:00+06:00', 'INVALID_FIELD'),
])
def test_strict_validation(key, value, code):
    e = event()
    e[key] = value
    with pytest.raises(APIError) as err:
        validate_event(e)
    assert err.value.code == code


@pytest.mark.parametrize('kind', SHAPES)
def test_required_keys(kind):
    base = event(kind, seq=1 if kind == 'SESSION_START' else 2)
    for key in ['session_id', 'seq', 'type', 'ts', 'received_at', *SHAPES[kind]]:
        for missing in [True, False]:
            e = deepcopy(base)
            if missing:
                del e[key]
            else:
                e[key] = None
            with pytest.raises(APIError) as err:
                validate_event(e)
            assert err.value.code == 'MISSING_FIELD'


def test_nullable_and_open_fields_and_extras():
    e = event('TRANSFER', memo=None)
    assert validate_event(e)['counterparty']['first_seen'] is None
    e['counterparty']['bank'] = ' bank '
    e['memo'] = ''
    e['extra'] = {'x': 1}
    assert validate_event(e)['memo'] == ''
    assert 'extra' not in business_event(e)
    del e['counterparty']['first_seen']
    with pytest.raises(APIError, match='MISSING_FIELD'):
        validate_event(e)
    login = event('LOGIN', amount=900, memo='ignore')
    assert 'amount' not in business_event(login)
    assert 'memo' not in business_event(login)


@pytest.mark.parametrize('kind,key,val', [('TRANSFER', 'rail', 'cash'), ('CARD_TXN', 'entry_mode', 'pos'),
                                         ('ANALYST_VERDICT', 'verdict', 'GOOD'), ('LOGIN', 'success', 1)])
def test_enums_and_bool(kind, key, val):
    with pytest.raises(APIError, match='INVALID_FIELD'):
        validate_event(event(kind, **{key: val}))


def test_profile_and_date():
    for key, val in [('segment', 'student'), ('age_band', '10'), ('avg_monthly_out', True)]:
        e = event()
        e['customer'][key] = val
        with pytest.raises(APIError, match='INVALID_FIELD'):
            validate_event(e)
    e = event('TRANSFER')
    e['counterparty']['first_seen'] = '2026-02-30'
    with pytest.raises(APIError, match='INVALID_FIELD'):
        validate_event(e)


def test_reference_checks_and_large_integer():
    e = event(amount=10**80 + 1)
    assert validate_event(e)['amount'] == 10**80 + 1
    with pytest.raises(APIError, match='UNKNOWN_SESSION'):
        validate_references(e, None)
    validate_references(event('SESSION_START', seq=1), None)
    with pytest.raises(APIError, match='UNKNOWN_ACCOUNT'):
        validate_references(e, {'accounts': {}})
    internal = event('TRANSFER', rail='INTERNAL')
    with pytest.raises(APIError, match='UNKNOWN_ACCOUNT'):
        validate_references(internal, {'accounts': {'A': {}}})


def test_payload_identity_is_strict():
    assert canonical({'x': True}) != canonical({'x': 1})
    assert canonical({'x': 1.0}) != canonical({'x': 1})
    assert canonical({'x': None}) != canonical({})
    assert canonical({'a': [1, 2]}) != canonical({'a': [2, 1]})
    assert canonical({'a': 1, 'b': 2}) == canonical({'b': 2, 'a': 1})


@pytest.mark.parametrize('kind', [k for k in SHAPES if k not in {'TRANSFER', 'MFS_CASHOUT'}])
def test_memo_extra_is_ignored_on_unlisted_event_types(kind):
    e = event(kind, seq=1 if kind == 'SESSION_START' else 2, memo={'ignored': True})
    assert validate_event(e)['memo'] == {'ignored': True}
    assert 'memo' not in business_event(e)


def test_wire_integer_beyond_python_default_digit_limit_is_exact():
    import json
    amount = 10**5000 + 1
    e = event(amount=amount)
    parsed = parse_json(json.dumps(e))
    assert validate_event(parsed)['amount'] == amount
    assert canonical({'amount': amount}).endswith('1}')
