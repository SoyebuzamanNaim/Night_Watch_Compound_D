import json
from pathlib import Path

import pytest

from app.rules import MISSING, OPERATORS, evaluate_condition, evaluate_leaf
from tests.builders import event

VECTORS = json.loads((Path(__file__).resolve().parents[1] / 'contest_pack/tests/OPERATOR_VECTORS.json').read_text())


def test_vector_count_and_operator_coverage():
    assert len(VECTORS['leaf_vectors']) == 66
    assert len(VECTORS['condition_vectors']) == 8
    assert {v['operator'] for v in VECTORS['leaf_vectors']} == OPERATORS


@pytest.mark.parametrize('vector', VECTORS['leaf_vectors'], ids=lambda v: v['id'])
def test_independent_leaf_vector(vector):
    fact = vector['fact'] if vector['fact_present'] else MISSING
    assert evaluate_leaf(fact, vector['operator'], vector['value']) is vector['expected']


@pytest.mark.parametrize('vector', VECTORS['condition_vectors'], ids=lambda v: v['id'])
def test_independent_condition_vector(vector):
    current = event('TRANSFER')
    current.pop('memo', None)
    facts = {}
    for name, value in vector['facts'].items():
        if name.startswith('event.'):
            parts = name.split('.')[1:]
            target = current
            for part in parts[:-1]:
                target = target.setdefault(part, {})
            target[parts[-1]] = value
        else:
            facts[name] = value
    assert evaluate_condition(vector['condition'], current, facts) is vector['expected']


def test_nested_containers_keep_boolean_integer_distinct():
    assert evaluate_leaf([True], 'eq', [1]) is False
    assert evaluate_leaf({'a': True}, 'eq', {'a': 1}) is False
    assert evaluate_leaf([True], 'not_in', [[1]]) is True
