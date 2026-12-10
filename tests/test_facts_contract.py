from app.features import KNOWN_FACTS, compute_facts, resolve_fact
from tests.builders import compiled, compiled_rule
from tests.test_feature_registry import current, sample, state


def test_known_requested_only_and_missing_undefined_concepts():
    e = current()
    facts = compute_facts(e, state([]), {'f.failed_logins_45m', 'f.card_30m', 'event.amount', 'unknown.risk', 'f.out_count_17m'})
    assert facts == {'f.failed_logins_45m': 0, 'f.card_30m': None}
    assert resolve_fact('unknown.risk', e, facts) is None
    assert resolve_fact('f.out_count_17m', e, facts) is None
    assert resolve_fact('event.amount', e, facts) == 30
    assert resolve_fact('event.memo', e, facts) is None
    e['memo'] = ''
    assert resolve_fact('event.memo', e, facts) == ''
    e['unknown'] = 10
    assert resolve_fact('event.unknown', e, facts) is None
    assert resolve_fact('event.customer.id.0', e, facts) is None


def test_history_before_rule_introduction_and_declines_count():
    prior = sample('TRANSFER', amount=80)
    prior['decision'] = 'DECLINE'  # decision is irrelevant; valid history counts.
    history = [prior, sample('LOGIN', seq=2, success=False)]
    before = state(history)
    assert compute_facts(current(), before, {'f.out_count_10m', 'f.failed_logins_45m'}) == {
        'f.out_count_10m': 1, 'f.failed_logins_45m': 1}
    # Reading a new dependency never clears or replays history and has no effects.
    assert len(before['history']) == 2
    assert compute_facts(current(), before, {'f.out_sum_15m'})['f.out_sum_15m'] == 80
    assert compute_facts(current(), state([]), {'f.out_count_10m'})['f.out_count_10m'] == 0


def test_dependencies_after_stop_and_disabled_only_are_exact():
    from app.rules import dependencies
    first = compiled_rule(fact='f.out_count_10m', stop=True)
    later = compiled_rule(fact='f.failed_logins_45m', id='Later', when={'any': [
        {'fact': 'f.failed_logins_45m', 'op': 'gte', 'value': 2},
        {'not': {'fact': 'event.amount', 'op': 'gt', 'value': 0}},
    ]})
    disabled = compiled_rule(fact='f.card_30m', id='Disabled', enabled=False)
    deps = dependencies(compiled(first, later, disabled))
    assert deps.intersection(KNOWN_FACTS) == {'f.out_count_10m', 'f.failed_logins_45m'}
    assert compute_facts(current(), state([]), deps) == {'f.out_count_10m': 0, 'f.failed_logins_45m': 0}
