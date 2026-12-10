"""Registry-driven, pure Night Watch facts from one session's processed history.

The registry is the sole definition of feature grouping, filters, windows,
measurement and current inclusion. None is the public missing/null value.
"""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from app.validation import business_event

MISSING = object()
REGISTRY = json.loads((Path(__file__).parent / 'data/feature_registry.json').read_text())
FEATURES = {row['keyword']: row for row in REGISTRY['features']}
BUILTINS = {row['keyword']: row for row in REGISTRY['builtins']}
EVENT_FIELDS = frozenset(REGISTRY['explicit_event_fields'])
KNOWN_FACTS = frozenset(FEATURES) | frozenset(BUILTINS)
assert len(FEATURES) == 49 and len(BUILTINS) == 8
assert sum(row['include_current_event'] for row in FEATURES.values()) == 6


def _path(event, path):
    value = event
    for part in path.split('.'):
        if type(value) is not dict or part not in value:
            return MISSING
        value = value[part]
    return value


def _present(value):
    return value is not MISSING and value is not None


def _typed_key(value):
    """Canonical JSON identity, including nested boolean/number distinctions."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _equal(left, right):
    return _present(left) and _present(right) and type(left) is type(right) and _typed_key(left) == _typed_key(right)


def _filtered(event, filters):
    for condition in filters:
        value = _path(event, condition['path'])
        expected = condition['value']
        op = condition['op']
        if op == 'is_missing':
            matches = not _present(value)
        elif op == 'eq':
            matches = _equal(value, expected)
        elif op == 'gte':
            matches = type(value) is int and type(expected) is int and value >= expected
        elif op == 'lte':
            matches = type(value) is int and type(expected) is int and value <= expected
        else:
            raise ValueError('Unsupported filter in trusted feature registry')
        if not matches:
            return False
    return True


def _feature(row, event, history, now):
    group = row['group_key']
    key = _path(event, group['current'])
    if not _present(key):
        return None
    lower = now - timedelta(minutes=row['window_minutes']) if row['window_minutes'] is not None else None
    candidates = history
    if row['include_current_event']:
        candidates = [*history, (event, now)]
    eligible = []
    for previous, stamp in candidates:
        if previous['type'] not in row['history_event_types']:
            continue
        if not _equal(_path(previous, group['history']), key):
            continue
        if lower is not None and not lower <= stamp <= now:
            continue
        if not _filtered(previous, row['filters']):
            continue
        eligible.append(previous)
    measure = row['measure']
    if measure == 'count':
        return len(eligible)
    if measure in {'latest_value', 'minutes_since'}:
        if not eligible:
            return row['empty_value']
        latest = max(eligible, key=lambda item: item['seq'])
        if measure == 'minutes_since':
            return (now - datetime.fromisoformat(latest['ts'])) // timedelta(minutes=1)
        value = _path(latest, row['value_path'])
        return value if _present(value) else None
    values = [_path(previous, row['value_path']) for previous in eligible]
    if measure == 'distinct_count':
        return len({_typed_key(value) for value in values if _present(value)})
    amounts = [value for value in values if type(value) is int]
    if measure == 'sum':
        return sum(amounts)
    if measure == 'max':
        return max(amounts, default=row['empty_value'])
    raise ValueError('Unsupported measure in trusted feature registry')


def _builtin(name, event, state, history, now):
    if event['type'] not in BUILTINS[name]['applies_to_event_types']:
        return None
    if name == 'account.balance':
        account = state.get('accounts', {}).get(event.get('account_id'))
        return account['balance'] if account is not None else None
    if name == 'txn.hour':
        return now.hour
    if name == 'txn.geo_is_home':
        geo, home = _path(event, 'geo'), _path(event, 'customer.home_geo')
        return _equal(geo, home) if _present(geo) and _present(home) else None
    if name == 'txn.amount_pct_of_monthly_avg':
        amount, average = _path(event, 'amount'), _path(event, 'customer.avg_monthly_out')
        if type(amount) is not int or type(average) is not int:
            return None
        return amount * 100 // max(1, average)
    first_seen = _path(event, 'counterparty.first_seen')
    if name == 'counterparty.is_new':
        return first_seen is None if first_seen is not MISSING else None
    if name == 'counterparty.first_seen_days':
        return (now.date() - date.fromisoformat(first_seen)).days if _present(first_seen) else None
    payee = _path(event, 'counterparty.account_id')
    if name == 'counterparty.confirmed_fraud':
        return payee in state.get('confirmed_fraud', []) if _present(payee) else None
    if name == 'counterparty.mins_since_beneficiary_add':
        customer = _path(event, 'customer.id')
        if not _present(customer) or not _present(payee):
            return None
        candidates = [previous for previous, _ in history if previous['type'] == 'BENEFICIARY_ADD'
                      and _equal(_path(previous, 'customer.id'), customer)
                      and _equal(_path(previous, 'beneficiary.account_id'), payee)]
        if not candidates:
            return None
        latest = max(candidates, key=lambda item: item['seq'])
        return (now - datetime.fromisoformat(latest['ts'])) // timedelta(minutes=1)
    raise ValueError('Unsupported builtin in trusted feature registry')


def compute_facts(event, state, dependencies):
    """Resolve exactly the known requested features/builtins, before current effects.

    `state.history` contains every valid processed event once and excludes current.
    It is never pruned based on the live ruleset. Callers own durable history.
    """
    requested = KNOWN_FACTS.intersection(dependencies)
    if not requested:
        return {}
    current = business_event(event)
    now = datetime.fromisoformat(current['ts'])
    history = [(business_event(previous), datetime.fromisoformat(previous['ts']))
               for previous in state.get('history', [])]
    facts = {}
    for name in sorted(requested):
        if name in FEATURES:
            facts[name] = _feature(FEATURES[name], current, history, now)
        else:
            facts[name] = _builtin(name, current, state, history, now)
    return facts


def resolve_fact(name, event, facts):
    """Unknown keywords and absent/null paths are missing; no array path syntax."""
    if name in EVENT_FIELDS:
        value = _path(business_event(event), name.removeprefix('event.'))
        return value if _present(value) else None
    if name in KNOWN_FACTS:
        return facts.get(name)
    return None
