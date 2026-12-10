"""Shallow, closed JSON Schema shared by both structured-output providers."""

OPERATORS = ('eq', 'neq', 'gt', 'gte', 'lt', 'lte', 'in', 'not_in', 'contains_any', 'is_missing')
DECISIONS = ('APPROVE', 'HOLD', 'DECLINE')
REASONS = ('ACCOUNT_TAKEOVER', 'MULE_ACTIVITY', 'SOCIAL_ENGINEERING_SCAM', 'CARD_TESTING', 'DORMANT_REACTIVATION', 'NONE')
MISSING_FACT = '__MISSING__'
SCHEMA_VERSION = 1
API_REVISION = '2026-05-20'


def closed(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


def variant(kind, **properties):
    return closed({'node_id': {'type': 'integer'}, 'kind': {'type': 'string', 'enum': [kind]}, **properties})


NODE_SCHEMA = {'anyOf': [
    variant('leaf', fact={'type': 'string'}, op={'type': 'string', 'enum': list(OPERATORS)}, value_json={'type': 'string'}),
    variant('all', children={'type': 'array', 'items': {'type': 'integer'}}),
    variant('any', children={'type': 'array', 'items': {'type': 'integer'}}),
    variant('not', child={'type': 'integer'}),
]}
OUTCOME_SCHEMA = closed({'decision': {'type': 'string', 'enum': list(DECISIONS)},
                         'reason': {'type': 'string', 'enum': list(REASONS)}, 'freeze': {'type': 'boolean'}})
TRANSPORT_SCHEMA = closed({'rules': {'type': 'array', 'items': closed({
    'id': {'type': 'string'}, 'root': {'type': 'integer'},
    'nodes': {'type': 'array', 'items': NODE_SCHEMA}, 'then': OUTCOME_SCHEMA, 'stop': {'type': 'boolean'},
})}})
