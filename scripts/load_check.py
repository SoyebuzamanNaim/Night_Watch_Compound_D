"""External HTTP benchmark with independent banking oracles and real provider phases.

No provider mocks, credentials, test-only server routes or database access are used.
The empty-rules phase intentionally requires no model call under the contract.
"""
import argparse
import asyncio
import hashlib
import ipaddress
import json
import math
import statistics
import time
import uuid
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

APP_ROOT = Path(__file__).resolve().parent.parent


def strict_equal(left, right):
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return left.keys() == right.keys() and all(strict_equal(left[k], right[k]) for k in left)
    if type(left) is list:
        return len(left) == len(right) and all(strict_equal(a, b) for a, b in zip(left, right))
    return left == right


def ack():
    return {'decision': 'ACK', 'reason_codes': ['NONE'], 'matched_rules': [], 'actions': []}


def money(balance, decision='APPROVE', reasons=None, matched=None, facts=None):
    result = {'decision': decision, 'reason_codes': reasons or ['NONE'], 'matched_rules': matched or [],
              'actions': [], 'balance_after': balance}
    if facts is not None:
        result['facts'] = facts
    return result


def rules_hash(rules):
    raw = json.dumps(rules, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def whitespace_variant(rules):
    """A fresh exact-content cache identity, without adding any rule condition."""
    result = deepcopy(rules)
    # Binary whitespace provides a unique nonce while leaving English meaning intact.
    suffix = '\n' + ''.join('\t' if bit == '1' else ' ' for bit in f'{uuid.uuid4().int:0128b}')
    for rule in result['rules']:
        rule['text'] += suffix
    return result


def latency_summary(records):
    values = sorted(record['elapsed_ms'] for record in records)
    return {'count': len(values), 'p50_ms': statistics.median(values) if values else None,
            'p95_ms': values[max(0, math.ceil(len(values) * .95) - 1)] if values else None,
            'max_ms': max(values) if values else None,
            'timeouts': sum(record['timeout'] for record in records),
            'at_or_above_eight_seconds': sum(value >= 8000 for value in values),
            'http_status_counts': dict(Counter(str(record['http_status']) for record in records)),
            'failed_requests': sum(not record['passed'] for record in records)}


def environment_label(base_url):
    parsed = urlsplit(base_url)
    host = parsed.hostname or ''
    local = host.lower() == 'localhost'
    try:
        local = local or ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    return {'target': 'local HTTP service' if local else 'external HTTP service',
            'public_https': not local and parsed.scheme == 'https',
            'render_hostname': host.endswith('.onrender.com'),
            'render_plan_region_deployed_sha_verified': False,
            'hosted_render_verified': False,
            'note': 'Local latency is not Render latency.' if local else
                    'External URL exercised; this benchmark alone does not verify Render plan, region or deployed SHA.'}


class Benchmark:
    def __init__(self, base_url, fixture):
        self.base_url = base_url.rstrip('/')
        self.fixture = fixture
        self.records = []
        registry = json.loads((APP_ROOT / 'contest_pack/spec/FEATURE_REGISTRY.json').read_text())
        self.known_facts = {row['keyword'] for category in ['features', 'builtins'] for row in registry[category]}
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(8),
                                       limits=httpx.Limits(max_connections=100, max_keepalive_connections=30))
        self.run_id = uuid.uuid4().hex
        self.template = deepcopy(fixture['deliveries'][0]['event'])
        self.transfer_template = next(deepcopy(item['event']) for item in fixture['deliveries']
                                      if item['event']['type'] == 'TRANSFER')
        self.customer = deepcopy(self.transfer_template['customer'])
        self.account = self.transfer_template['account_id']
        self.opening = next(account['balance'] for account in self.template['config']['accounts']
                            if account['account_id'] == self.account)

    def session(self, phase, index):
        return f'load-{self.run_id}-{phase}-{index}'

    def start_event(self, session, rules):
        e = deepcopy(self.template)
        e['session_id'] = session
        e['config']['rules'] = deepcopy(rules)
        return e

    def event(self, session, seq, kind, amount=None):
        # seq drives ordering; ts increases strictly. received_at is valid but not used by the oracle.
        stamp = (datetime.fromisoformat(self.template['ts']) + timedelta(seconds=seq)).isoformat()
        e = {'session_id': session, 'seq': seq, 'type': kind, 'ts': stamp, 'received_at': stamp}
        if kind in {'LOGIN', 'PASSWORD_RESET', 'BILL_PAY', 'SALARY_CREDIT', 'TRANSFER'}:
            e['customer'] = deepcopy(self.customer)
        if kind in {'BILL_PAY', 'SALARY_CREDIT', 'TRANSFER'}:
            e.update(account_id=self.account, amount=amount)
        if kind == 'LOGIN':
            e.update(device_id='load-device', geo='Dhaka', success=False)
        elif kind == 'PASSWORD_RESET':
            e.update(device_id='load-device', method='SMS_OTP')
        elif kind == 'BILL_PAY':
            e['biller_category'] = 'ELECTRICITY'
        elif kind == 'SALARY_CREDIT':
            e['source'] = 'Synthetic load-check employer'
        elif kind == 'TRANSFER':
            e.update(rail='NPSB', device_id='load-device', geo='Dhaka',
                     counterparty=deepcopy(self.transfer_template['counterparty']))
        return e

    def check(self, status, body, expected, expected_status, exact_body):
        failures = []
        if status != expected_status:
            failures.append({'field': 'HTTP status', 'expected': expected_status, 'actual': status})
        if type(body) is not dict:
            return failures + [{'field': 'JSON body', 'expected': 'object', 'actual': body}]
        if exact_body is not None:
            if not strict_equal(body, exact_body):
                failures.append({'field': 'exact stored duplicate body', 'expected': exact_body, 'actual': body})
            return failures
        for key, value in expected.items():
            if key == 'facts':
                actual = body.get('facts')
                if type(actual) is not dict:
                    failures.append({'field': 'facts', 'expected': value, 'actual': actual})
                    continue
                for fact, expected_value in value.items():
                    if not strict_equal(actual.get(fact), expected_value):
                        failures.append({'field': 'facts.' + fact, 'expected': expected_value,
                                         'actual': actual.get(fact)})
                unexpected = sorted((set(actual) & self.known_facts) - set(value))
                if unexpected:
                    failures.append({'field': 'unused known facts', 'actual': unexpected})
                echoed = sorted(name for name in actual if name.startswith('event.'))
                if echoed:
                    failures.append({'field': 'event fields echoed as facts', 'actual': echoed})
            elif key not in body or not strict_equal(body[key], value):
                failures.append({'field': key, 'expected': value, 'actual': body.get(key)})
        if 'balance_after' in expected:
            if type(body.get('explanation')) is not str or not body['explanation'].strip():
                failures.append({'field': 'explanation', 'expected': 'nonempty human-readable string',
                                 'actual': body.get('explanation')})
        if 'facts' not in expected and type(body.get('facts')) is dict:
            unexpected = sorted(set(body['facts']) & self.known_facts)
            if unexpected:
                failures.append({'field': 'unused known facts', 'actual': unexpected})
        return failures

    async def request(self, phase, label, event, expected, expected_status=200, duplicate_of=None):
        started = datetime.now(timezone.utc)
        before = time.perf_counter()
        status, body, error, timeout = None, None, None, False
        try:
            # A single external eight-second envelope includes connection, upload and response body.
            async with asyncio.timeout(8):
                response = await self.client.post(self.base_url + '/decide', json=event)
                status = response.status_code
                try:
                    body = response.json()
                except ValueError:
                    body = response.text[:500]
        except (TimeoutError, httpx.TimeoutException):
            error, timeout = 'external eight-second request timeout', True
        except httpx.HTTPError as exc:
            error = type(exc).__name__
        elapsed = (time.perf_counter() - before) * 1000
        exact = duplicate_of.get('body') if duplicate_of is not None else None
        required_status = duplicate_of['http_status'] if duplicate_of is not None else expected_status
        failures = self.check(status, body, expected, required_status, exact)
        if error:
            failures.append({'field': 'transport', 'actual': error})
        if elapsed >= 8000:
            failures.append({'field': 'latency', 'expected': '<8000ms', 'actual_ms': elapsed})
        record = {'phase': phase, 'label': label, 'session_id': event['session_id'], 'seq': event['seq'],
                  'type': event['type'], 'started': started.isoformat(),
                  'finished': datetime.now(timezone.utc).isoformat(), 'elapsed_ms': elapsed,
                  'http_status': status, 'timeout': timeout, 'transport_error': error,
                  'passed': not failures, 'failures': failures, 'body': body,
                  'duplicate': duplicate_of is not None}
        self.records.append(record)
        return record

    async def provider_phases(self):
        cold_rules = whitespace_variant(self.template['config']['rules'])
        cold_sessions = [self.session('cold', i) for i in range(5)]
        warm_sessions = [self.session('warm', i) for i in range(5)]
        cold_records = await asyncio.gather(*(self.request('provider_cold_starts', f'cold-start-{i}',
                          self.start_event(session, cold_rules), ack()) for i, session in enumerate(cold_sessions)))
        await asyncio.gather(*(self.request('provider_warm_starts', f'warm-start-{i}',
                               self.start_event(session, cold_rules), ack()) for i, session in enumerate(warm_sessions)))
        update_delivery = next(item for item in self.fixture['deliveries'] if item['event']['type'] == 'RULES_UPDATE')
        update_rules = whitespace_variant(update_delivery['event']['rules'])
        by_seq = {item['event']['seq']: item for item in self.fixture['deliveries']}

        async def provider_flow(session):
            async def original(seq):
                item = by_seq[seq]
                e = deepcopy(item['event'])
                e['session_id'] = session
                if e['type'] == 'RULES_UPDATE':
                    e['rules'] = deepcopy(update_rules)
                expected = {key: value for key, value in item['body'].items() if key != 'explanation'}
                return await self.request('provider_rule_updates_and_sample', f'official-derived-seq-{seq}', e, expected)

            await original(2)
            # Actual sample wave order is [4,3], overlapping inside 100ms.
            task4 = asyncio.create_task(original(4))
            await asyncio.sleep(.01)
            task3 = asyncio.create_task(original(3))
            await asyncio.gather(task4, task3)
            await original(5)
            held = await original(6)
            e6 = deepcopy(by_seq[6]['event'])
            e6['session_id'] = session
            await self.request('provider_rule_updates_and_sample', 'duplicate-original-held-payment', e6,
                               by_seq[6]['body'], duplicate_of=held)
            # A deterministic incoming credit exposes the final spendable balance through the public API.
            credit = self.event(session, 7, 'SALARY_CREDIT', amount=1)
            credit['ts'] = by_seq[7]['event']['ts']
            credit['received_at'] = credit['ts']
            await self.request('provider_rule_updates_and_sample', 'final-balance-probe-credit',
                               credit, money(self.opening - 15000 + 1))
            end = self.event(session, 8, 'SESSION_END')
            end['ts'] = (datetime.fromisoformat(credit['ts']) + timedelta(seconds=1)).isoformat()
            end['received_at'] = end['ts']
            await self.request('provider_rule_updates_and_sample', 'session-end', end, ack())

        # Even failed compiles establish config/accounts by contract. Continue to expose downstream failures.
        await asyncio.gather(*(provider_flow(session) for session in [*cold_sessions, *warm_sessions]))
        return {'shared_ruleset_sha256': rules_hash(cold_rules), 'update_ruleset_sha256': rules_hash(update_rules),
                'cold_concurrency': 5, 'warm_concurrency': 5,
                'cache_cold_claim': 'New random whitespace suffix changes exact ruleset content; server cache miss is intended, not directly observed.',
                'cache_warm_claim': 'Same complete ruleset content reused; cache hit is intended, not directly observed.',
                'singleflight_claim': 'Five simultaneous starts share full content; server/provider call count is not observable from HTTP alone.',
                'initial_cold_start_failures': sum(not record['passed'] for record in cold_records),
                'oracle': 'Original Night 0 rules and graded responses; [4,3] wave; held sender 65000, then incoming 1 -> 65001. No mocks.'}

    async def empty_rules_phases(self, history_events):
        empty = {'version': 'load-empty-' + self.run_id,
                 'default': {'decision': 'APPROVE', 'reason': 'NONE'}, 'rules': []}
        sessions = [self.session('empty', i) for i in range(5)]
        starts = {session: self.start_event(session, empty) for session in sessions}
        start_results = await asyncio.gather(*(self.request('empty_rules_starts', 'no-model-start', starts[session], ack())
                                               for session in sessions))
        start_records = dict(zip(sessions, start_results))
        balances = {session: self.opening for session in sessions}
        next_seq = {session: 2 for session in sessions}

        async def warmup(session):
            for index in range(history_events):
                seq = next_seq[session]
                kind = ['LOGIN', 'BILL_PAY', 'TRANSFER', 'SALARY_CREDIT', 'PASSWORD_RESET'][index % 5]
                amount = {'BILL_PAY': 1, 'TRANSFER': 2, 'SALARY_CREDIT': 3}.get(kind)
                if kind in {'BILL_PAY', 'TRANSFER'}:
                    balances[session] -= amount
                elif kind == 'SALARY_CREDIT':
                    balances[session] += amount
                expected = money(balances[session]) if amount is not None else ack()
                await self.request('empty_rules_history_warmup', 'history-' + str(index),
                                   self.event(session, seq, kind, amount), expected)
                next_seq[session] += 1

        await asyncio.gather(*(warmup(session) for session in sessions))
        wave = []
        originals = {}
        for session in sessions:
            seq = next_seq[session]
            before = balances[session]
            events = [
                (self.event(session, seq, 'LOGIN'), ack()),
                (self.event(session, seq + 1, 'BILL_PAY', 7), money(before - 7)),
                (self.event(session, seq + 2, 'SALARY_CREDIT', 11), money(before + 4)),
                (self.event(session, seq + 3, 'TRANSFER', 9), money(before - 5)),
                (dict(self.event(session, seq + 4, 'RULES_UPDATE'), rules=deepcopy(empty)), ack()),
            ]
            originals[session] = events[1]
            # Five unique events reversed, plus an exact duplicate of the bill payment: six per session.
            wave.extend((session, e, expected, False) for e, expected in reversed(events))
            wave.append((session, deepcopy(events[1][0]), deepcopy(events[1][1]), True))
            balances[session] = before - 5
            next_seq[session] = seq + 5
        launched = time.perf_counter()
        tasks = []
        launch_offsets = []
        for session, e, expected, duplicate in wave:
            launch_offsets.append((time.perf_counter() - launched) * 1000)
            task = asyncio.create_task(self.request('empty_rules_burst_30',
                                       'burst-duplicate' if duplicate else 'burst-reversed', e, expected))
            tasks.append((session, e, duplicate, task))
            # Schedule the whole burst in one turn; per-task sleeps add client jitter.
        await asyncio.gather(*(task for _, _, _, task in tasks))
        # Compare duplicate bodies to the application's own first response, including explanation/facts.
        for session in sessions:
            bill_seq = originals[session][0]['seq']
            copies = [task.result() for sid, e, _, task in tasks if sid == session and e['seq'] == bill_seq]
            first = copies[0]
            for duplicate in copies[1:]:
                if duplicate['http_status'] != first['http_status'] or not strict_equal(duplicate['body'], first['body']):
                    duplicate['failures'].append({'field': 'exact concurrent duplicate status/body',
                                                  'expected_status': first['http_status'], 'expected_body': first['body']})
                    duplicate['passed'] = False
                duplicate['duplicate'] = True

        async def final_probe(session):
            seq = next_seq[session]
            balances[session] -= 1
            await self.request('empty_rules_final_balances', 'final-one-taka-debit',
                               self.event(session, seq, 'BILL_PAY', 1), money(balances[session]))
            end = self.event(session, seq + 1, 'SESSION_END')
            ended = await self.request('empty_rules_final_balances', 'session-end', end, ack())
            await self.request('empty_rules_final_balances', 'duplicate-after-session-end', end, ack(), duplicate_of=ended)
            # The original start must still replay after all money/history/update work.
            await self.request('empty_rules_final_balances', 'old-start-after-session-end', starts[session], ack(),
                               duplicate_of=start_records[session])

        await asyncio.gather(*(final_probe(session) for session in sessions))
        return {'sessions': 5, 'history_events_per_session': history_events, 'burst_requests': len(wave),
                'burst_unique_events': 25, 'burst_duplicate_requests': 5,
                'burst_launch_span_ms': max(launch_offsets) - min(launch_offsets),
                'all_wave_deliveries_launched_within_100ms': max(launch_offsets) - min(launch_offsets) <= 100,
                'expected_final_available_balances': balances,
                'oracle': 'Each warmup cycle: debit1 + debit2 + credit3 = net0; remainder calculated sequentially. Burst: debit7 + credit11 - debit9 = net-5; final probe debit1. Duplicated bill never debits again.',
                'compiler_note': 'No enabled rules: local empty artifact is permitted by contract; this phase proves no real-provider capability.'}

    def phase_results(self):
        phases = {}
        names = ['provider_cold_starts', 'provider_warm_starts', 'provider_rule_updates_and_sample',
                 'empty_rules_starts', 'empty_rules_history_warmup', 'empty_rules_burst_30',
                 'empty_rules_final_balances']
        for name in names:
            records = [record for record in self.records if record['phase'] == name]
            status = ('PASS' if all(record['passed'] for record in records) else 'FAIL') if records else 'NOT_RUN'
            phases[name] = {'status': status,
                            **latency_summary(records),
                            'failures': [{'label': record['label'], 'session_id': record['session_id'],
                                          'seq': record['seq'], 'checks': record['failures']}
                                         for record in records if not record['passed']]}
        return phases


async def run(args):
    fixture_path = APP_ROOT / 'contest_pack/sources/Night_Watch_Night_0.json'
    fixture = json.loads(fixture_path.read_text())
    benchmark = Benchmark(args.base_url, fixture)
    started = datetime.now(timezone.utc)
    report = {'started': started.isoformat(), 'command': ['python', 'scripts/load_check.py', '--base-url', args.base_url,
              '--report', str(args.report), '--history-events', str(args.history_events)],
              'base_url': args.base_url.rstrip('/'), 'environment': environment_label(args.base_url),
              'fixture': str(fixture_path.relative_to(APP_ROOT)),
              'fixture_sha256': hashlib.sha256(fixture_path.read_bytes()).hexdigest(),
              'provider_mocked': False, 'external_timeout_seconds': 8,
              'scope': 'empty-rules baseline only; provider phases NOT_RUN' if args.empty_only else 'provider phases and deterministic baseline',
              'hidden_tests_run': False,
              'metric_scope': 'External per-request wall time only. DB pool/gap/compiler/engine/commit timings need separate server evidence.'}
    try:
        if not args.empty_only:
            try:
                report['provider_exercise'] = await benchmark.provider_phases()
            except Exception as exc:
                report['provider_phase_error'] = type(exc).__name__
        # Provider failures never prevent the independent no-model baseline.
        try:
            report['empty_rules_baseline'] = await benchmark.empty_rules_phases(args.history_events)
        except Exception as exc:
            report['empty_rules_phase_error'] = type(exc).__name__
    finally:
        await benchmark.client.aclose()
        report['finished'] = datetime.now(timezone.utc).isoformat()
        report['phases'] = benchmark.phase_results()
        report['summary'] = latency_summary(benchmark.records)
        report['slowest_requests'] = sorted(benchmark.records, key=lambda record: record['elapsed_ms'], reverse=True)[:10]
        report['requests'] = benchmark.records
        wave_ok = report.get('empty_rules_baseline', {}).get('all_wave_deliveries_launched_within_100ms', False)
        report['status'] = 'PASS' if (not report.get('provider_phase_error') and not report.get('empty_rules_phase_error') and benchmark.records
                                   and all(record['passed'] for record in benchmark.records) and wave_ok) else 'FAIL'
        if args.empty_only and report['status'] == 'PASS':
            report['status'] = 'PASS_BASELINE_ONLY'
            report['command'].append('--empty-only')
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'status': report['status'], 'summary': report['summary'],
                      'phases': {name: value['status'] for name, value in report['phases'].items()},
                      'report': str(args.report)}, ensure_ascii=False))
    return 0 if report['status'] in {'PASS', 'PASS_BASELINE_ONLY'} else 1


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True, help='Actual running HTTP(S) API base URL; never starts a mock server.')
    parser.add_argument('--report', required=True, type=Path, help='JSON evidence output path.')
    parser.add_argument('--history-events', type=int, default=100, help='Valid warmup events per empty-rules session (default: 100).')
    parser.add_argument('--empty-only', action='store_true', help='Run only the deterministic baseline; explicitly leaves real-provider phases NOT_RUN.')
    args = parser.parse_args()
    parsed = urlsplit(args.base_url)
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        parser.error('--base-url must be an HTTP(S) URL without credentials, query or fragment')
    if args.history_events < 0:
        parser.error('--history-events must be nonnegative')
    return args


if __name__ == '__main__':
    raise SystemExit(asyncio.run(run(arguments())))
