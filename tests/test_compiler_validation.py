import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.compiler.schema import MISSING_FACT, TRANSPORT_SCHEMA
from app.compiler.validation import InvalidArtifact, exact_json, lower_transport, strict_json
from scripts.provider_smoke import extended_corpus


def raw_rule(text='If the amount is at least 7, hold it as an account takeover and keep checking the rest.', **kwargs):
    rule = {'id': 'R', 'priority': 3, 'enabled': True, 'text': text}
    rule.update(kwargs)
    return {'version': 'same-label', 'default': {'decision': 'APPROVE', 'reason': 'NONE'}, 'rules': [rule]}


def transport(condition=None, decision='HOLD', reason='ACCOUNT_TAKEOVER', freeze=False, stop=False, rule_id='R'):
    condition = condition if condition is not None else {'fact': 'event.amount', 'op': 'gte', 'value': 7}
    nodes = []

    def flat(c):
        node_id = len(nodes)
        node = {'node_id': node_id}
        nodes.append(node)
        if 'fact' in c:
            node.update(kind='leaf', fact=c['fact'], op=c['op'], value_json=json.dumps(c['value'], ensure_ascii=False))
        elif 'not' in c:
            node.update(kind='not', child=flat(c['not']))
        else:
            kind = next(iter(c))
            node.update(kind=kind, children=[flat(x) for x in c[kind]])
        return node_id

    root = flat(condition)
    return {'rules': [{'id': rule_id, 'root': root, 'nodes': nodes,
                       'then': {'decision': decision, 'reason': reason, 'freeze': freeze}, 'stop': stop}]}


@pytest.mark.parametrize('depth', range(1, 6))
def test_all_permitted_condition_depths(depth):
    c = {'fact': 'event.amount', 'op': 'gte', 'value': 7}
    for _ in range(depth - 1):
        c = {'not': c}
    assert lower_transport(transport(c), raw_rule())['rules'][0]['when'] == c


@pytest.mark.parametrize('condition', [{'all': []}, {'any': []}, {'not': {'all': []}}])
def test_empty_groups_and_negation(condition):
    assert lower_transport(transport(condition), raw_rule())['rules'][0]['when'] == condition


@pytest.mark.parametrize('value,text', [
    (True, 'true'), (1, 'the number 1'), ('true', 'the string "true"'), ('7000', 'the string "7000"'),
    (7000, '7000'), (None, 'null'), ([1, True, '1', None], 'one of these: 1, true, "1", null'),
    (-5, '-5'), (2147483648, '2147483648'), (9007199254740993, '9007199254740993'),
    ('Cash', '"Cash"'), (' cash ', '" cash "'), ('GROCERY', '"GROCERY"'), ('', '""'),
    ('টাকা', '"টাকা"'), ('e\u0301', '"e\u0301"'), ('quote " backslash \\', '"quote \\" backslash \\\\"'),
])
def test_literals_preserve_exact_types_codepoints_and_precision(value, text):
    c = {'fact': 'counterparty.is_new', 'op': 'eq', 'value': value}
    source = raw_rule(f'If whether the payee is new equals {text}, hold it as an account takeover and keep checking the rest.')
    actual = lower_transport(transport(c), source)['rules'][0]['when']['value']
    assert type(actual) is type(value)
    assert actual == value


@pytest.mark.parametrize('op', ['in', 'not_in', 'contains_any'])
def test_empty_lists_are_preserved(op):
    c = {'fact': 'event.memo', 'op': op, 'value': []}
    assert lower_transport(transport(c), raw_rule())['rules'][0]['when'] == c


def test_unknown_concept_is_explicit_missing_not_failure():
    c = {'fact': MISSING_FACT, 'op': 'gte', 'value': 7}
    assert lower_transport(transport(c), raw_rule('If the risk score is at least 7, hold it as an account takeover and keep checking the rest.'))['rules'][0]['when'] == c


def test_metadata_and_disabled_rules_remain_application_owned():
    raw = raw_rule()
    raw['rules'].append({'id': 'disabled', 'enabled': False, 'priority': -2, 'text': 'ignored'})
    actual = lower_transport(transport(), raw)
    assert actual['version'] == raw['version']
    assert actual['default'] == raw['default']
    assert actual['rules'][0]['priority'] == 3
    assert actual['rules'][1] == raw['rules'][1]


def test_official_night0_golden_start_and_update_are_exact_transport_lowerings():
    fixture = json.loads((Path(__file__).parents[1] / 'contest_pack/sources/Night_Watch_Night_0.json').read_text())
    first = {'all': [{'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60},
                     {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True},
                     {'any': [{'fact': 'event.amount', 'op': 'gte', 'value': 50000},
                              {'fact': 'f.out_count_10m', 'op': 'gte', 'value': 1}]}]}
    second = {'all': [{'fact': 'f.failed_logins_45m', 'op': 'gte', 'value': 2},
                      {'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60}]}
    start = fixture['deliveries'][0]['event']['config']['rules']
    update = fixture['deliveries'][4]['event']['rules']
    t1 = transport(first, 'DECLINE', freeze=True, stop=True, rule_id='R-ATO-02')
    t2 = transport(second, rule_id='R-ATO-03')
    assert lower_transport(t1, start)['rules'][0]['when'] == first
    both = {'rules': [t1['rules'][0], t2['rules'][0]]}
    actual = lower_transport(both, update)
    assert actual['rules'][0]['when'] == first
    assert actual['rules'][1]['when'] == second


@pytest.mark.parametrize('mutate', [
    lambda t: t.update(extra=True),
    lambda t: t['rules'].clear(),
    lambda t: t['rules'].append(deepcopy(t['rules'][0])),
    lambda t: t['rules'][0].update(id='invented'),
    lambda t: t['rules'][0]['nodes'][0].update(op='regex'),
    lambda t: t['rules'][0]['nodes'][0].update(fact='f.out_count_17m'),
    lambda t: t['rules'][0]['nodes'][0].update(value_json='NaN'),
    lambda t: t['rules'][0]['nodes'][0].update(value_json='7.0'),
    lambda t: t['rules'][0]['nodes'][0].update(value_json='8'),
    lambda t: t['rules'][0]['nodes'][0].update(value_json='"7"'),
    lambda t: t['rules'][0]['nodes'][0].update(node_id=True),
    lambda t: t['rules'][0].update(root=0.0),
    lambda t: t['rules'][0]['nodes'].append(deepcopy(t['rules'][0]['nodes'][0])),
    lambda t: t['rules'][0]['nodes'].append({'node_id': 1, 'kind': 'all', 'children': []}),
    lambda t: t['rules'][0].update(root=99),
    lambda t: t['rules'][0].update(stop=True),
    lambda t: t['rules'][0]['then'].update(decision='DECLINE'),
    lambda t: t['rules'][0]['then'].update(reason='CARD_TESTING'),
    lambda t: t['rules'][0]['then'].update(freeze=True),
])
def test_structural_and_detectable_semantic_faults_rejected(mutate):
    t = transport()
    mutate(t)
    with pytest.raises(InvalidArtifact):
        lower_transport(t, raw_rule())


@pytest.mark.parametrize('nodes,root', [
    ([{'node_id': 0, 'kind': 'not', 'child': 0}], 0),
    ([{'node_id': 0, 'kind': 'all', 'children': [1, 1]}, {'node_id': 1, 'kind': 'all', 'children': []}], 0),
    ([{'node_id': 0, 'kind': 'not', 'child': 1}], 0),
])
def test_invalid_graphs_rejected(nodes, root):
    t = transport()
    t['rules'][0].update(nodes=nodes, root=root)
    with pytest.raises(InvalidArtifact):
        lower_transport(t, raw_rule())


def test_depth_six_rejected():
    c = {'all': []}
    for _ in range(5):
        c = {'not': c}
    with pytest.raises(InvalidArtifact):
        lower_transport(transport(c), raw_rule())


@pytest.mark.parametrize('text', ['', 'null', '[] trailing', '{', '{"x":1,"x":2}', 'Infinity', '-Infinity'])
def test_strict_json_rejects_malformed_duplicate_or_non_json_constant(text):
    if text == 'null':
        assert strict_json(text) is None
    else:
        with pytest.raises(InvalidArtifact):
            strict_json(text)


def test_portable_schema_every_object_closed_required_and_anyof():
    def inspect(value):
        if isinstance(value, dict):
            assert 'oneOf' not in value and 'discriminator' not in value
            if value.get('type') == 'object':
                assert value['additionalProperties'] is False
                assert set(value['required']) == set(value['properties'])
            for item in value.values():
                inspect(item)
        elif isinstance(value, list):
            for item in value:
                inspect(item)
    inspect(TRANSPORT_SCHEMA)


@pytest.mark.parametrize('source,value', [('true', False), ('false', True), ('"true"', None), ('7', None)])
def test_explicit_boolean_and_null_literal_contradictions_rejected(source, value):
    raw = raw_rule(f'If whether the payee is new equals {source}, hold it as an account takeover and keep checking the rest.')
    c = {'fact': 'counterparty.is_new', 'op': 'eq', 'value': value}
    with pytest.raises(InvalidArtifact):
        lower_transport(transport(c), raw)


def test_compact_registry_retains_every_semantic_row_column_and_event_path():
    from app.compiler import COMPACT_REGISTRY, FEATURE_COLUMNS
    from app.compiler.validation import REGISTRY
    assert len(COMPACT_REGISTRY['features']) == 49
    assert len(COMPACT_REGISTRY['builtins']) == 8
    assert len(COMPACT_REGISTRY['event_fields']) == 36
    assert COMPACT_REGISTRY['event_fields'] == REGISTRY['explicit_event_fields']
    for row, original in zip(COMPACT_REGISTRY['features'], REGISTRY['features']):
        restored = dict(zip(FEATURE_COLUMNS, row))
        for key in FEATURE_COLUMNS:
            if key == 'group_key':
                expected = [original[key]['current'], original[key]['history']]
                value = COMPACT_REGISTRY['group_keys'][restored[key]]
            elif key == 'history_event_types':
                expected = original[key]
                value = COMPACT_REGISTRY['event_type_sets'][restored[key]]
            else:
                expected = original[key]
                value = restored[key]
            assert exact_json(value, expected)
    for row, original in zip(COMPACT_REGISTRY['builtins'], REGISTRY['builtins']):
        assert row[0] == original['keyword']
        assert row[1] == original['value_type']
        assert COMPACT_REGISTRY['event_type_sets'][row[2]] == original['applies_to_event_types']
        assert row[3] == original['expression']


@pytest.mark.parametrize('case', extended_corpus(), ids=lambda c: c['name'])
def test_extended_independent_goldens_are_valid_exact_transport_fixtures(case):
    expected = case['expected'][0]
    t = transport(expected['when'], expected['then']['decision'], expected['then']['reason'],
                  expected['then']['freeze'], expected['stop'], case['raw']['rules'][0]['id'])
    actual = lower_transport(t, case['raw'])['rules'][0]
    assert {k: actual[k] for k in ('when', 'then', 'stop')} == expected


@pytest.mark.parametrize('text,expected', [
    ('{"node_id":3,"node_id":3}', {'node_id': 3}),
    ('{"x":{"a":[true,1]},"x":{"a":[true,1]}}', {'x': {'a': [True, 1]}}),
])
def test_identical_repeated_json_members_have_one_exact_meaning(text, expected):
    assert strict_json(text) == expected


@pytest.mark.parametrize('text', ['{"node_id":3,"node_id":4}', '{"x":true,"x":1}',
                                 '{"x":1,"x":1.0}', '{"x":[1,true],"x":[true,1]}'])
def test_conflicting_duplicate_json_members_still_rejected_with_strict_types(text):
    with pytest.raises(InvalidArtifact, match='Conflicting duplicate'):
        strict_json(text)


def test_groq_repeated_node_id_members_lower_without_confusing_duplicate_nodes():
    raw = raw_rule()
    text = '{"rules":[{"id":"R","root":0,"nodes":[{"node_id":0,"kind":"leaf","fact":"event.amount","op":"gte","value_json":"7","node_id":0}],"then":{"decision":"HOLD","reason":"ACCOUNT_TAKEOVER","freeze":false},"stop":false}]}'
    actual = lower_transport(strict_json(text), raw)
    assert actual['rules'][0]['when'] == {'fact': 'event.amount', 'op': 'gte', 'value': 7}
