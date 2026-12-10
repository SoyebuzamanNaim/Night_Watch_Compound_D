"""Total rule interpreter; no IO, model calls, or inferred fraud conditions."""
import unicodedata

MISSING = object()
OPERATORS = frozenset({'eq', 'neq', 'gt', 'gte', 'lt', 'lte', 'in', 'not_in', 'contains_any', 'is_missing'})


def strict_equal(left, right):
    """JSON equality with booleans distinct from integers, including inside containers."""
    if type(left) is not type(right):
        return False
    if type(left) is list:
        return len(left) == len(right) and all(strict_equal(a, b) for a, b in zip(left, right))
    if type(left) is dict:
        return left.keys() == right.keys() and all(strict_equal(left[k], right[k]) for k in left)
    return left == right


def evaluate_leaf(fact, op, value):
    """Every leaf returns bool. Null and the absent sentinel share missing semantics."""
    missing = fact is None or fact is MISSING
    if op == 'is_missing':
        return missing
    if missing:
        return False
    if op in {'eq', 'neq'}:
        if type(fact) is not type(value) or type(fact) not in {str, int, bool, list, dict}:
            return False
        equal = strict_equal(fact, value)
        return equal if op == 'eq' else not equal
    if op in {'gt', 'gte', 'lt', 'lte'}:
        if type(fact) is not int or type(value) is not int:
            return False
        if op == 'gt':
            return fact > value
        if op == 'gte':
            return fact >= value
        if op == 'lt':
            return fact < value
        return fact <= value
    if op in {'in', 'not_in'}:
        if type(value) is not list or type(fact) not in {str, int, bool, list, dict}:
            return False
        matched = any(strict_equal(fact, item) for item in value)
        return matched if op == 'in' else not matched
    if op == 'contains_any':
        if type(fact) is not str or type(value) is not list or any(type(v) is not str for v in value):
            return False
        haystack = unicodedata.normalize('NFC', fact).lower()
        return any(unicodedata.normalize('NFC', needle).lower() in haystack for needle in value)
    return False


def evaluate_condition(condition, event, facts):
    from app.features import resolve_fact

    if 'all' in condition:
        return all(evaluate_condition(c, event, facts) for c in condition['all'])
    if 'any' in condition:
        return any(evaluate_condition(c, event, facts) for c in condition['any'])
    if 'not' in condition:
        return not evaluate_condition(condition['not'], event, facts)
    return evaluate_leaf(resolve_fact(condition['fact'], event, facts), condition['op'], condition['value'])


def dependencies(compiled):
    result = set()

    def visit(condition):
        if 'fact' in condition:
            result.add(condition['fact'])
        elif 'not' in condition:
            visit(condition['not'])
        else:
            for child in condition.get('all', condition.get('any', [])):
                visit(child)

    for rule in compiled['rules']:
        if rule['enabled']:
            visit(rule['when'])
    return result


def combine_matches(matches, default):
    """ASSUMPTION A1: severity and stable reason union; source leaves aggregation unspecified."""
    if not matches:
        return default['decision'], [default['reason']]
    severity = {'APPROVE': 0, 'HOLD': 1, 'DECLINE': 2}
    decision = max((r['then']['decision'] for r in matches), key=severity.__getitem__)
    reasons = list(dict.fromkeys(r['then']['reason'] for r in matches))
    substantive = [reason for reason in reasons if reason != 'NONE']
    return decision, substantive or ['NONE']


def evaluate_rules(compiled, event, facts):
    matches = []
    enabled = (r for r in compiled['rules'] if r['enabled'])
    for rule in sorted(enabled, key=lambda r: (r['priority'], r['id'])):
        if evaluate_condition(rule['when'], event, facts):
            matches.append(rule)
            if rule['stop']:
                break
    decision, reasons = combine_matches(matches, compiled['default'])
    return {
        'decision': decision,
        'reason_codes': reasons,
        'matched_rules': [r['id'] for r in matches],
        'freeze': any(r['then']['decision'] == 'DECLINE' and r['then'].get('freeze', False) for r in matches),
    }
