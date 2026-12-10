"""Pure bank transitions. The dispatcher commits detached state and exact reply atomically."""
import json
from copy import deepcopy
from datetime import datetime

from app.models import Transition
from app.rules import dependencies, evaluate_rules
from app.validation import INCOMING, MONEY


def ack():
    return {'decision': 'ACK', 'reason_codes': ['NONE'], 'matched_rules': [], 'actions': []}


def initial_state(event):
    config = deepcopy(event['config'])
    raw_rules = config['rules']
    return {
        'config': config,
        'next_seq': 1,
        'accounts': {a['account_id']: {'customer_id': a['customer_id'], 'balance': a['balance'], 'frozen': False}
                     for a in config['accounts']},
        'compiled': {'version': raw_rules['version'], 'default': deepcopy(raw_rules['default']), 'rules': []},
        'history': [], 'holds': {}, 'capacity': {}, 'confirmed_fraud': [], 'skipped': [], 'ended': False,
    }


def _verdict(state, event):
    ref_seq = event['ref_seq']
    referenced = next((e for e in reversed(state['history']) if e['seq'] == ref_seq), None)
    if referenced is None:
        return
    if event['verdict'] == 'FRAUD' and referenced['type'] == 'TRANSFER':
        payee = referenced['counterparty']['account_id']
        if payee not in state['confirmed_fraud']:
            state['confirmed_fraud'].append(payee)
    hold = state['holds'].get(str(ref_seq))
    if hold is None or hold['resolved']:
        return
    if event['verdict'] == 'FRAUD':
        state['accounts'][hold['account_id']]['balance'] += hold['amount']
    elif hold['receiver'] is not None:
        state['accounts'][hold['receiver']]['balance'] += hold['amount']
    hold['resolved'] = True


def _money_response(decision, reasons, account, explanation, matched=None, actions=None, facts=None):
    response = {'decision': decision, 'reason_codes': reasons, 'matched_rules': matched or [], 'actions': actions or [],
                'balance_after': account['balance'], 'explanation': explanation}
    if facts is not None:
        response['facts'] = facts
    return response


def _money(state, event):
    from app.features import compute_facts

    account = state['accounts'][event['account_id']]
    amount = event['amount']
    if event['type'] in INCOMING:
        account['balance'] += amount
        return _money_response('APPROVE', ['NONE'], account,
                               f"APPROVE: incoming credit of {amount} Taka; available balance {account['balance']}.")
    if account['frozen']:
        return _money_response('DECLINE', ['ACCOUNT_FROZEN'], account,
                               'DECLINE: the source account is frozen; balance unchanged.')
    if account['balance'] < amount:
        return _money_response('DECLINE', ['INSUFFICIENT_FUNDS'], account,
                               f"DECLINE: available balance {account['balance']} is lower than {amount} Taka.")

    compiled = state['compiled']
    facts = compute_facts(event, state, dependencies(compiled))
    outcome = evaluate_rules(compiled, event, facts)
    decision, reasons = outcome['decision'], outcome['reason_codes']
    bucket = datetime.fromisoformat(event['ts']).strftime('%Y-%m-%dT%H')
    capacity_override = decision == 'HOLD' and state['capacity'].get(bucket, 0) >= state['config']['hold_capacity_per_hour']
    if capacity_override:
        decision, reasons = 'APPROVE', ['HOLD_CAPACITY_EXCEEDED']
    actions = []
    if decision == 'DECLINE' and outcome['freeze']:
        account['frozen'] = True
        actions = [{'type': 'FREEZE', 'account_id': event['account_id']}]

    receiver = event['counterparty']['account_id'] if event['type'] == 'TRANSFER' and event['rail'] == 'INTERNAL' else None
    if decision in {'APPROVE', 'HOLD'}:
        account['balance'] -= amount
    if decision == 'APPROVE' and receiver is not None:
        state['accounts'][receiver]['balance'] += amount
    if decision == 'HOLD':
        state['capacity'][bucket] = state['capacity'].get(bucket, 0) + 1
        state['holds'][str(event['seq'])] = {'account_id': event['account_id'], 'amount': amount,
                                           'receiver': receiver, 'resolved': False}

    matched = outcome['matched_rules']
    basis = f"matched rules {', '.join(matched)}" if matched else 'the live ruleset default (no rule matched)'
    explanation = f"{decision}: {basis}; reasons {', '.join(reasons)}"
    if capacity_override:
        explanation += '; the requested hold became APPROVE because this Dhaka hour has no hold capacity remaining'
    if actions:
        explanation += '; the matched decline rule freezes the source account'
    explanation += '; facts: ' + json.dumps(facts, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    explanation += f"; available balance {account['balance']} Taka."
    return _money_response(decision, reasons, account, explanation, matched, actions, facts)


def apply_event(state, event, compiled=None, compilation_failed=False):
    """Apply one validated, ordered event to a detached snapshot. No persistence or provider IO."""
    kind = event['type']
    working = initial_state(event) if state is None and kind == 'SESSION_START' else deepcopy(state)
    if working is None:
        raise ValueError('Session must exist before applying a non-start event')
    if event['seq'] != working['next_seq']:
        raise ValueError('Event is not at the ordered session cursor')
    if kind == 'SESSION_START' and working['history']:
        raise ValueError('Session already initialized')
    status, response = 200, ack()
    if kind in {'SESSION_START', 'RULES_UPDATE'}:
        if compilation_failed:
            status, response = 422, {'error': 'COMPILATION_FAILED'}
        elif compiled is not None:
            working['compiled'] = deepcopy(compiled)
        else:
            raw = event['config']['rules'] if kind == 'SESSION_START' else event['rules']
            if any(rule['enabled'] for rule in raw['rules']):
                raise ValueError('Enabled rules require an explicit compiler result')
            working['compiled'] = deepcopy(raw)
    elif kind == 'ANALYST_VERDICT':
        _verdict(working, event)
    elif kind == 'SESSION_END':
        working['ended'] = True
    elif kind in MONEY:
        response = _money(working, event)
    working['history'].append(deepcopy(event))
    working['next_seq'] = event['seq'] + 1
    return Transition(working, status, response)
