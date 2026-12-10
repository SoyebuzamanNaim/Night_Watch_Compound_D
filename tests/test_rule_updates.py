from copy import deepcopy

from app.ledger import apply_event
from tests.builders import compiled, compiled_rule, event
from tests.test_ledger import start


def test_failed_start_keeps_config_accounts_and_default_consumes_slot():
    e = event('SESSION_START', seq=1)
    e['config']['rules']['default'] = {'decision': 'HOLD', 'reason': 'CARD_TESTING'}
    t = apply_event(None, e, compilation_failed=True)
    assert t.status == 422 and t.body == {'error': 'COMPILATION_FAILED'}
    assert t.state['next_seq'] == 2
    assert t.state['compiled']['rules'] == []
    assert t.state['accounts']['A']['balance'] == 100
    later = apply_event(t.state, event())
    assert later.body['decision'] == 'HOLD'
    assert later.body['reason_codes'] == ['CARD_TESTING']
    assert later.body['facts'] == {}


def test_failed_update_retains_every_state_component_except_history_and_cursor():
    old = compiled(compiled_rule())
    held = apply_event(start(old), event())
    snapshot = deepcopy(held.state)
    t = apply_event(held.state, event('RULES_UPDATE', seq=3), compilation_failed=True)
    assert t.status == 422
    for key in ['compiled', 'accounts', 'holds', 'capacity', 'confirmed_fraud', 'skipped']:
        assert t.state[key] == snapshot[key]
    assert len(t.state['history']) == len(snapshot['history']) + 1
    assert t.state['next_seq'] == 4


def test_complete_replacement_preserves_pre_update_history_and_new_feature_reads_it():
    state = start(compiled(compiled_rule('DECLINE')))
    state = apply_event(state, event('LOGIN', success=False)).state
    state = apply_event(state, event('LOGIN', seq=3, success=False)).state
    new = compiled(compiled_rule('HOLD', fact='f.failed_logins_45m', op='gte', value=2, id='NEW'))
    updated = apply_event(state, event('RULES_UPDATE', seq=4), compiled=new)
    assert updated.body['decision'] == 'ACK'
    assert len(updated.state['compiled']['rules']) == 1
    t = apply_event(updated.state, event(seq=5))
    assert t.body['decision'] == 'HOLD'
    assert t.body['matched_rules'] == ['NEW']
    assert t.body['facts'] == {'f.failed_logins_45m': 2}
    assert len(t.state['history']) == 5


def test_end_preserves_rules_holds_and_history_for_repository_replay():
    held = apply_event(start(compiled(compiled_rule())), event())
    ended = apply_event(held.state, event('SESSION_END', seq=3))
    assert ended.state['holds'] == held.state['holds']
    assert ended.state['compiled'] == held.state['compiled']
    assert ended.state['ended']
