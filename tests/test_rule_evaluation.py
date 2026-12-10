from app.rules import dependencies, evaluate_rules
from tests.builders import compiled, compiled_rule, event


def test_priority_codepoint_sorting_disabled_and_matching_stop():
    rules = compiled(
        compiled_rule(id='z', priority=0, enabled=False),
        compiled_rule(id='é', priority=1),
        compiled_rule(id='a', priority=1),
        compiled_rule(id='A', priority=1, stop=True),
        compiled_rule(id='first', priority=0, op='gt', value=100, stop=True),
    )
    result = evaluate_rules(rules, event(amount=30), {})
    assert result['matched_rules'] == ['A']
    assert result['decision'] == 'HOLD'


def test_nonmatching_stop_does_not_stop_default():
    rules = compiled(compiled_rule(op='gt', value=1000, stop=True), decision='DECLINE', reason='CARD_TESTING')
    assert evaluate_rules(rules, event(), {}) == {
        'decision': 'DECLINE', 'reason_codes': ['CARD_TESTING'], 'matched_rules': [], 'freeze': False,
    }


def test_assumption_a1_severity_stable_unique_reasons_and_none_suppression():
    approve = compiled_rule('APPROVE', id='a', then={'decision': 'APPROVE', 'reason': 'NONE', 'freeze': False})
    hold = compiled_rule('HOLD', id='b')
    decline = compiled_rule('DECLINE', id='c', then={'decision': 'DECLINE', 'reason': 'MULE_ACTIVITY', 'freeze': True})
    repeated = compiled_rule('HOLD', id='d')
    rules = compiled(hold, repeated, decline, approve, decision='HOLD')
    result = evaluate_rules(rules, event(), {})
    assert result == {'decision': 'DECLINE', 'reason_codes': ['ACCOUNT_TAKEOVER', 'MULE_ACTIVITY'],
                      'matched_rules': ['a', 'b', 'c', 'd'], 'freeze': True}


def test_dependencies_include_after_stop_nested_and_exclude_disabled():
    first = compiled_rule(stop=True, fact='f.out_count_10m')
    later = compiled_rule(id='later', when={'all': [{'not': {'fact': 'account.balance', 'op': 'gt', 'value': 0}},
                                                {'any': [{'fact': 'event.amount', 'op': 'lt', 'value': 0},
                                                         {'fact': 'f.last_memo', 'op': 'is_missing', 'value': None}]}]})
    disabled = {'id': 'off', 'priority': 1, 'enabled': False, 'text': 'no AST needed'}
    assert dependencies(compiled(first, later, disabled)) == {'f.out_count_10m', 'account.balance', 'event.amount', 'f.last_memo'}


def test_unknown_concept_negated_missing_and_five_levels():
    leaf = {'fact': '__MISSING__', 'op': 'neq', 'value': 1}
    condition = {'not': {'all': [{'any': [{'not': leaf}]}]}}
    r = compiled_rule(when=condition)
    assert evaluate_rules(compiled(r), event(), {})['decision'] == 'APPROVE'
