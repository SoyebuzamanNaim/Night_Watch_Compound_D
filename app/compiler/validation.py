"""Validate provider graphs before lowering to the deterministic runtime grammar."""
import json
import re
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from jsonschema import Draft202012Validator

from app.compiler.schema import MISSING_FACT, OPERATORS, OUTCOME_SCHEMA, TRANSPORT_SCHEMA

REGISTRY_BYTES = (Path(__file__).parent.parent / 'data/feature_registry.json').read_bytes()
REGISTRY = json.loads(REGISTRY_BYTES)
REGISTRY_HASH = sha256(REGISTRY_BYTES).hexdigest()
KNOWN_FACTS = frozenset(REGISTRY['explicit_event_fields']) | frozenset(
    x['keyword'] for group in ('features', 'builtins') for x in REGISTRY[group])
VALIDATOR = Draft202012Validator(TRANSPORT_SCHEMA)
OUTCOME_VALIDATOR = Draft202012Validator(OUTCOME_SCHEMA)
QUOTE = re.compile(r'"(?:\\.|[^"\\])*"')
NUMBER = re.compile(r'(?<![\w.])-?\d+(?![\w.])')
ENUMS = frozenset(('LOGIN', 'DEVICE_CHANGE', 'SIM_SWAP', 'PASSWORD_RESET', 'BENEFICIARY_ADD', 'TRANSFER',
                  'MFS_CASHOUT', 'CARD_TXN', 'BILL_PAY', 'SALARY_CREDIT', 'REMITTANCE_IN', 'ANALYST_VERDICT',
                  'SESSION_START', 'SESSION_END', 'RULES_UPDATE', 'NPSB', 'BEFTN', 'RTGS', 'INTERNAL',
                  'STUDENT', 'SALARIED', 'BUSINESS', 'ELDERLY', 'EXPAT_FAMILY', 'GENERAL',
                  '18-25', '26-35', '36-45', '46-59', '60+', 'ONLINE', 'POS', 'FRAUD', 'LEGIT'))
REASON_WORDS = {'ACCOUNT_TAKEOVER': 'account takeover', 'MULE_ACTIVITY': 'mule activity',
                'SOCIAL_ENGINEERING_SCAM': 'social engineering scam', 'CARD_TESTING': 'card testing',
                'DORMANT_REACTIVATION': 'dormant reactivation', 'NONE': 'no fraud reason'}


class InvalidArtifact(ValueError):
    """Safe constant diagnostics only; never include provider text or secret values."""


def strict_json(text):
    def reject_constant(_):
        raise InvalidArtifact('Non-JSON numeric constant')

    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                # Groq strict mode can repeat the same member. Identical values have one
                # unambiguous meaning; conflicting members remain invalid, with strict types.
                if not exact_json(result[key], value):
                    raise InvalidArtifact('Conflicting duplicate JSON object key')
                continue
            result[key] = value
        return result

    try:
        return json.loads(text, parse_constant=reject_constant, object_pairs_hook=object_pairs)
    except InvalidArtifact:
        raise
    except (ValueError, TypeError, RecursionError):
        raise InvalidArtifact('Malformed JSON') from None


def exact_json(left, right):
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return left.keys() == right.keys() and all(exact_json(left[k], right[k]) for k in left)
    if type(left) is list:
        return len(left) == len(right) and all(exact_json(a, b) for a, b in zip(left, right))
    return left == right


def _literal_check(value, source):
    """Catch invented/rounded numeric and open-string literals, without interpreting conditions."""
    quoted = []
    for match in QUOTE.finditer(source):
        try:
            quoted.append(json.loads(match.group()))
        except ValueError:
            # Ordinary spoken quotes may include literal unescaped backslashes; preserve them as data.
            quoted.append(match.group()[1:-1])
    numbers = {int(match.group()) for match in NUMBER.finditer(QUOTE.sub('', source))}

    def visit(item):
        if type(item) is int:
            if item not in numbers:
                raise InvalidArtifact('Numeric literal absent from source')
        elif type(item) is str:
            if item not in quoted and item not in ENUMS:
                raise InvalidArtifact('String literal absent from source')
        elif type(item) is list:
            for child in item:
                visit(child)
        elif type(item) is bool:
            stated = set(re.findall(r'\b(true|false)\b', QUOTE.sub('', source).lower()))
            if stated and str(item).lower() not in stated:
                raise InvalidArtifact('Boolean literal contradicts source')
        elif item is None:
            if not re.search(r'\bnull\b', QUOTE.sub('', source).lower()):
                raise InvalidArtifact('Null literal absent from source')
        elif type(item) is dict:
            # Values may be any exact JSON type; keys/values in object literals must also survive source.
            for key, child in item.items():
                visit(key)
                visit(child)
        else:
            raise InvalidArtifact('Rule numbers must be whole integers')

    visit(value)


def _outcome_check(rule, source):
    outcome = rule['then']
    if not OUTCOME_VALIDATOR.is_valid(outcome) or type(rule['stop']) is not bool:
        raise InvalidArtifact('Invalid outcome or stop')
    if outcome['freeze'] and outcome['decision'] != 'DECLINE':
        raise InvalidArtifact('Freeze requires decline')
    plain = QUOTE.sub('', source).lower().replace('’', "'")
    decisions = set(re.findall(r'\b(approve|hold|decline) it\b', plain))
    if len(decisions) == 1 and outcome['decision'].lower() not in decisions:
        raise InvalidArtifact('Decision contradicts source')
    reasons = {key for key, words in REASON_WORDS.items() if words in plain}
    if len(reasons) == 1 and outcome['reason'] not in reasons:
        raise InvalidArtifact('Reason contradicts source')
    wants_freeze = bool(re.search(r'\bfreeze the account\b', plain))
    if outcome['freeze'] is not wants_freeze:
        raise InvalidArtifact('Freeze contradicts source')
    stated_stop = bool(re.search(r"\b(?:don't|do not) check any further rules\b", plain))
    stated_continue = 'keep checking the rest' in plain
    if stated_stop != stated_continue and rule['stop'] is not stated_stop:
        raise InvalidArtifact('Stop contradicts source')


def validate_condition(condition, source, level=1):
    if level > 5 or type(condition) is not dict:
        raise InvalidArtifact('Invalid condition depth or type')
    if set(condition) == {'fact', 'op', 'value'}:
        if type(condition['fact']) is not str or condition['fact'] not in KNOWN_FACTS | {MISSING_FACT}:
            raise InvalidArtifact('Unregistered generated keyword')
        if condition['op'] not in OPERATORS:
            raise InvalidArtifact('Unknown generated operator')
        if condition['op'] != 'is_missing':
            _literal_check(condition['value'], source)
        return
    if len(condition) != 1:
        raise InvalidArtifact('Mixed condition forms')
    form = next(iter(condition))
    if form in {'all', 'any'} and type(condition[form]) is list:
        for child in condition[form]:
            validate_condition(child, source, level + 1)
    elif form == 'not':
        validate_condition(condition[form], source, level + 1)
    else:
        raise InvalidArtifact('Invalid condition form')


def lower_transport(transport, raw):
    if not VALIDATOR.is_valid(transport):
        raise InvalidArtifact('Provider schema violation')
    source = {r['id']: r for r in raw['rules'] if r['enabled']}
    output = transport['rules']
    if len(output) != len(source) or len({r['id'] for r in output}) != len(output):
        raise InvalidArtifact('Missing or duplicate enabled rule')
    if {r['id'] for r in output} != set(source):
        raise InvalidArtifact('Invented or omitted rule ID')
    lowered = {}
    for compiled in output:
        if type(compiled['root']) is not int:
            raise InvalidArtifact('Node IDs must be integers')
        nodes = {}
        for node in compiled['nodes']:
            if type(node['node_id']) is not int or node['node_id'] in nodes:
                raise InvalidArtifact('Duplicate or noninteger node ID')
            nodes[node['node_id']] = node
        visited = set()

        def walk(node_id, level=1):
            if type(node_id) is not int or node_id not in nodes or node_id in visited or level > 5:
                raise InvalidArtifact('Cycle, shared node, missing reference or invalid depth')
            visited.add(node_id)
            node = nodes[node_id]
            if node['kind'] == 'leaf':
                return {'fact': node['fact'], 'op': node['op'], 'value': strict_json(node['value_json'])}
            if node['kind'] == 'not':
                return {'not': walk(node['child'], level + 1)}
            return {node['kind']: [walk(child, level + 1) for child in node['children']]}

        when = walk(compiled['root'])
        if visited != nodes.keys():
            raise InvalidArtifact('Unreachable condition nodes')
        original = source[compiled['id']]
        validate_condition(when, original['text'])
        _outcome_check(compiled, original['text'])
        lowered[compiled['id']] = {**deepcopy(original), 'when': when,
                                     'then': deepcopy(compiled['then']), 'stop': compiled['stop']}
    return {'version': raw['version'], 'default': deepcopy(raw['default']),
            'rules': [lowered[r['id']] if r['enabled'] else deepcopy(r) for r in raw['rules']]}


def _validate_cached(artifact, raw, key):
    if type(artifact) is not dict or artifact.get('_compiler', {}).get('key') != key:
        raise InvalidArtifact('Compiler cache identity mismatch')
    if not exact_json(artifact.get('version'), raw['version']) or not exact_json(artifact.get('default'), raw['default']):
        raise InvalidArtifact('Compiler cache metadata mismatch')
    rules = artifact.get('rules')
    if type(rules) is not list or len(rules) != len(raw['rules']):
        raise InvalidArtifact('Compiler cache rule coverage mismatch')
    for compiled, source in zip(rules, raw['rules']):
        for field in ('id', 'priority', 'enabled', 'text'):
            if not exact_json(compiled.get(field), source[field]):
                raise InvalidArtifact('Compiler cache input metadata mismatch')
        if source['enabled']:
            validate_condition(compiled.get('when'), source['text'])
            _outcome_check(compiled, source['text'])
    return deepcopy(artifact)


def validate_cached(artifact, raw, key):
    try:
        return _validate_cached(artifact, raw, key)
    except (KeyError, TypeError, AttributeError, RecursionError):
        raise InvalidArtifact('Malformed cached artifact structure') from None
