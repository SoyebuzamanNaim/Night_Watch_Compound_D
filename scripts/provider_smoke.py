"""Direct real-provider schema/golden probes, deliberately separate from mocked failover tests.

Run: python -m scripts.provider_smoke --provider gemini --env-file .env.secrets --report evidence/provider-gemini-live.json
No credential, request/response body or unsafe exception string is emitted.
"""
import argparse
import asyncio
import json
import re
import subprocess
import time
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import httpx

from app.compiler import COMPILER_VERSION, INSTRUCTIONS, INSTRUCTIONS_HASH, SCHEMA_HASH, Compiler
from app.compiler.providers import ProviderFailure, request_provider
from app.compiler.schema import API_REVISION
from app.compiler.validation import REGISTRY_HASH, VALIDATOR, InvalidArtifact, exact_json, lower_transport
from app.models import CompilationFailure
from app.settings import Settings


def corpus(fixture=None):
    cases = [{'name': 'simple-large-integer', 'raw': {'version': 'smoke-v1',
              'default': {'decision': 'APPROVE', 'reason': 'NONE'}, 'rules': [{
              'id': 'smoke-rule', 'priority': 7, 'enabled': True,
              'text': 'If the amount is at least 9007199254740993 Taka, hold it as an account takeover, and keep checking the rest.'}]},
              'expected': [{'when': {'fact': 'event.amount', 'op': 'gte', 'value': 9007199254740993},
                            'then': {'decision': 'HOLD', 'reason': 'ACCOUNT_TAKEOVER', 'freeze': False}, 'stop': False}]}]
    if fixture:
        official = json.loads(Path(fixture).read_text())
        first = {'all': [{'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60},
                         {'fact': 'counterparty.is_new', 'op': 'eq', 'value': True},
                         {'any': [{'fact': 'event.amount', 'op': 'gte', 'value': 50000},
                                  {'fact': 'f.out_count_10m', 'op': 'gte', 'value': 1}]}]}
        second = {'all': [{'fact': 'f.failed_logins_45m', 'op': 'gte', 'value': 2},
                          {'fact': 'f.mins_since_sim_swap', 'op': 'lte', 'value': 60}]}
        expected1 = {'when': first, 'then': {'decision': 'DECLINE', 'reason': 'ACCOUNT_TAKEOVER', 'freeze': True}, 'stop': True}
        expected2 = {'when': second, 'then': {'decision': 'HOLD', 'reason': 'ACCOUNT_TAKEOVER', 'freeze': False}, 'stop': False}
        starts = [d['event']['config']['rules'] for d in official['deliveries'] if d['event']['type'] == 'SESSION_START']
        updates = [d['event']['rules'] for d in official['deliveries'] if d['event']['type'] == 'RULES_UPDATE']
        cases.extend([{'name': 'night0-start', 'raw': starts[0], 'expected': [expected1]},
                      {'name': 'night0-update', 'raw': updates[0], 'expected': [expected1, expected2]}])
    return cases


def extended_corpus():
    leaf = {'fact': 'event.amount', 'op': 'gte', 'value': 7}
    less = {'fact': 'event.amount', 'op': 'lt', 'value': 10}
    nine = {'fact': 'event.amount', 'op': 'eq', 'value': 9}
    depth_cases = [
        ('If the amount is at least 7 Taka, hold it as an account takeover and keep checking the rest.', leaf),
        ('If it is not the case that the amount is at least 7 Taka, hold it as an account takeover and keep checking the rest.', {'not': leaf}),
        ('If it is not the case that both the amount is at least 7 Taka and the amount is less than 10 Taka, hold it as an account takeover and keep checking the rest.', {'not': {'all': [leaf, less]}}),
        ('If both of these conditions hold: it is not the case that both the amount is at least 7 Taka and the amount is less than 10 Taka; and the amount is not equal to 9 Taka, hold it as an account takeover and keep checking the rest.',
         {'all': [{'not': {'all': [leaf, less]}}, {'fact': 'event.amount', 'op': 'neq', 'value': 9}]}),
        ('If it is not the case that both the amount is at least 7 Taka and either the amount is less than 10 Taka or it is not the case that the amount equals 9 Taka, hold it as an account takeover and keep checking the rest.',
         {'not': {'all': [leaf, {'any': [less, {'not': nine}]}]}}),
    ]
    literal_cases = [
        ('If the memo contains any of these, ignoring case: "বোনাস", " Cash ", "é", "", approve it with no fraud reason and keep checking the rest.',
         {'fact': 'event.memo', 'op': 'contains_any', 'value': ['বোনাস', ' Cash ', 'é', '']}, 'APPROVE', 'NONE'),
        ('If the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 17 minutes before this one is at least 2, decline it as mule activity and keep checking the rest.',
         {'fact': '__MISSING__', 'op': 'gte', 'value': 2}, 'DECLINE', 'MULE_ACTIVITY'),
        ('If whether the payee is new equals the number 1, decline it as card testing and keep checking the rest.',
         {'fact': 'counterparty.is_new', 'op': 'eq', 'value': 1}, 'DECLINE', 'CARD_TESTING'),
        ('If all of an empty list of conditions are met, which is always true, hold it as a dormant reactivation and keep checking the rest.',
         {'all': []}, 'HOLD', 'DORMANT_REACTIVATION'),
        ('If the amount is one of an empty list of values, which is never true, approve it with no fraud reason and keep checking the rest.',
         {'fact': 'event.amount', 'op': 'in', 'value': []}, 'APPROVE', 'NONE'),
        ('If the risk score is missing or null, hold it as a social engineering scam and keep checking the rest.',
         {'fact': '__MISSING__', 'op': 'is_missing', 'value': None}, 'HOLD', 'SOCIAL_ENGINEERING_SCAM'),
        ('Hold it as an account takeover when the amount is 9007199254740993 Taka or more, and keep checking the rest.',
         {'fact': 'event.amount', 'op': 'gte', 'value': 9007199254740993}, 'HOLD', 'ACCOUNT_TAKEOVER'),
    ]
    # Independent cases remain in the corpus even if a model fails them.
    cases = []
    for index, (text, condition) in enumerate(depth_cases):
        cases.append((f'depth-{index+1}', text, condition, 'HOLD', 'ACCOUNT_TAKEOVER'))
    cases.extend((f'literal-{i+1}', *item) for i, item in enumerate(literal_cases))
    return [{'name': name, 'raw': {'version': name,
             'default': {'decision': 'APPROVE', 'reason': 'NONE'}, 'rules': [
             {'id': name, 'priority': 1, 'enabled': True, 'text': text}]}, 'expected': [
             {'when': condition, 'then': {'decision': decision, 'reason': reason, 'freeze': False}, 'stop': False}]}
            for name, text, condition, decision, reason in cases]


class ThinkingProbeSettings:
    """Explicit probe configuration without mutating the application's shared Settings."""
    def __init__(self, settings, thinking_level):
        self.base = settings
        self.gemini_thinking_level = thinking_level

    def __getattr__(self, name):
        return getattr(self.base, name)


def selected_cases(args):
    cases = corpus(args.fixture) + (extended_corpus() if args.extended else [])
    if args.only_cases:
        wanted = set(args.only_cases.split(','))
        available = {case['name'] for case in cases}
        if not wanted <= available:
            raise SystemExit('Unknown requested probe case')
        cases = [case for case in cases if case['name'] in wanted]
    return cases


class InjectedPrimaryTransport(httpx.AsyncBaseTransport):
    """Probe-only injection; Groq requests still use the real network transport."""
    def __init__(self, mode, timeout_seconds=2.8):
        self.mode = mode
        self.timeout_seconds = timeout_seconds
        self.real = httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, request):
        if request.url.host == 'generativelanguage.googleapis.com':
            if self.mode == 'timeout':
                await asyncio.sleep(self.timeout_seconds + .05)
                raise httpx.ReadTimeout('Injected primary timeout')
            return httpx.Response(503, json={'error': 'INJECTED_PRIMARY_UNAVAILABLE'},
                                  extensions={'nightwatch_injected': True})
        return await self.real.handle_async_request(request)

    async def aclose(self):
        await self.real.aclose()


def response_observer(report, artifact_dir=None):
    async def observe(response):
        provider = 'gemini' if response.request.url.host == 'generativelanguage.googleapis.com' else 'groq'
        entry = {'provider': provider, 'http_status': response.status_code,
                 'timestamp': datetime.now(timezone.utc).isoformat(),
                 'injected': response.extensions.get('nightwatch_injected', False)}
        headers = {}
        for name in ['x-ratelimit-limit-requests', 'x-ratelimit-limit-tokens',
                     'x-ratelimit-remaining-requests', 'x-ratelimit-remaining-tokens',
                     'x-ratelimit-reset-requests', 'x-ratelimit-reset-tokens', 'retry-after']:
            value = response.headers.get(name)
            if value and re.fullmatch(r'[0-9hms.]+', value):
                headers[name] = value
        entry['rate_limits'] = headers
        if response.status_code == 400:
            await response.aread()
            try:
                error = response.json().get('error', {})
                code = error.get('code')
                if type(code) is str and re.fullmatch(r'[a-z_]{1,64}', code):
                    entry['error_code'] = code
                # This field is generated synthetic rule text, not an HTTP error message/header.
                generated = error.get('failed_generation') if code == 'json_validate_failed' else None
                if artifact_dir and type(generated) is str:
                    target = Path(artifact_dir) / f'provider-failed-generation-{len(report.get("http_observations", [])):03d}.json'
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(json.dumps({'provider': provider, 'synthetic_failed_generation': generated},
                                                 ensure_ascii=False, indent=2) + '\n')
                    entry['failed_generation_artifact'] = str(target)
            except (ValueError, AttributeError, TypeError):
                pass
        if response.status_code == 200:
            await response.aread()
            try:
                envelope = response.json()
                usage = envelope.get('usage', {})
                if artifact_dir:
                    if provider == 'groq':
                        output = envelope.get('choices', [{}])[0].get('message', {}).get('content')
                    else:
                        output = [part.get('text') for step in envelope.get('steps', []) if type(step) is dict
                                  and step.get('type') == 'model_output' for part in step.get('content', [])
                                  if type(part) is dict and part.get('type') == 'text']
                    target = Path(artifact_dir) / f'provider-output-{len(report.get("http_observations", [])):03d}.json'
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(json.dumps({'provider': provider, 'synthetic_rule_output': output},
                                                 ensure_ascii=False, indent=2) + '\n')
                    entry['model_output_artifact'] = str(target)
                entry['usage'] = {key: value for key, value in usage.items()
                    if key in {'prompt_tokens', 'completion_tokens', 'total_tokens',
                               'total_input_tokens', 'total_output_tokens'} and type(value) is int}
            except (ValueError, AttributeError, TypeError):
                pass
        report.setdefault('http_observations', []).append(entry)
    return observe


async def run_cached(args, settings, report):
    providers = ['gemini', 'groq'] if args.provider == 'all' else [args.provider]
    async with httpx.AsyncClient(transport=InjectedPrimaryTransport(args.inject_primary, settings.gemini_timeout_ms / 1000) if args.inject_primary else httpx.AsyncHTTPTransport(retries=0), trust_env=False,
                                 event_hooks={'response': [response_observer(report, args.artifact_dir)]}) as client:
        for provider in providers:
            key = settings.gemini_api_key if provider == 'gemini' else settings.groq_api_key
            model = settings.gemini_model if provider == 'gemini' else settings.groq_model
            if not key:
                report['attempts'].append({'provider': provider, 'model': model, 'status': 'NOT_RUN', 'reason': 'missing_credential'})
                continue
            isolated = settings if args.inject_primary else (replace(settings, groq_api_key='') if provider == 'gemini' else replace(settings, gemini_api_key=''))
            compiler_settings = ThinkingProbeSettings(isolated, args.gemini_thinking_level) if args.gemini_thinking_level else isolated
            compiler = Compiler(compiler_settings, None, client)
            for case_index, case in enumerate(selected_cases(args)):
                if args.intercase_delay_ms and case_index:
                    await asyncio.sleep(args.intercase_delay_ms / 1000)
                source_hash = sha256(json.dumps(case['raw'], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
                for phase in ['cold', 'warm']:
                    entry = {'provider': provider, 'model': model, 'case': case['name'], 'source_hash': source_hash,
                             'rule_count': len(case['raw']['rules']), 'cache': phase + '-L1-no-database',
                             'started': datetime.now(timezone.utc).isoformat(), 'application_http_test': False}
                    ingress = time.monotonic()
                    if args.queue_delay_ms:
                        await asyncio.sleep(args.queue_delay_ms / 1000)
                    started = time.monotonic()
                    before = len(compiler.diagnostics)
                    try:
                        compiled = await compiler.compile_ruleset(case['raw'], ingress + 7.3)
                        actual = [{k: r[k] for k in ('when', 'then', 'stop')} for r in compiled['rules'] if r['enabled']]
                        correct = exact_json(actual, case['expected'])
                        entry.update(status='PASS' if correct else 'FAIL', ast_golden_pass=correct,
                                     provenance=compiled['_compiler'])
                        if args.artifact_dir:
                            target = Path(args.artifact_dir) / (case['name'] + '-' + phase + '.json')
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_text(json.dumps({'source': case['raw'], 'expected': case['expected'], 'actual': compiled}, ensure_ascii=False, indent=2) + '\n')
                            entry['artifact'] = str(target)
                    except CompilationFailure:
                        entry.update(status='FAIL', error='CompilationFailure')
                    entry['compiler_elapsed_ms'] = round((time.monotonic() - started) * 1000, 3)
                    entry['elapsed_ms'] = round((time.monotonic() - ingress) * 1000, 3)
                    entry['simulated_queue_ms'] = args.queue_delay_ms
                    entry['application_deadline_ms'] = 7300
                    entry['diagnostics'] = list(compiler.diagnostics)[before:]
                    entry['finished'] = datetime.now(timezone.utc).isoformat()
                    report['attempts'].append(entry)
                    report['status'] = 'RUNNING'
                    target_report = Path(args.report)
                    target_report.parent.mkdir(parents=True, exist_ok=True)
                    target_report.write_text(json.dumps(report, indent=2) + '\n')
                    print(provider, case['name'], phase, entry['status'], entry['elapsed_ms'], 'ms')
                    if phase == 'cold' and entry.get('error') == 'CompilationFailure':
                        report['attempts'].append({'provider': provider, 'model': model, 'case': case['name'],
                             'cache': 'warm-L1-no-database', 'status': 'NOT_RUN', 'reason': 'cold_failure_no_cached_artifact'})
                        break
            await compiler.close()
    report['finished'] = datetime.now(timezone.utc).isoformat()
    report['status'] = 'PASS' if report['attempts'] and all(x['status'] == 'PASS' for x in report['attempts']) else 'INCOMPLETE'
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['status'] == 'PASS' else 1


def load_secret_file(path):
    # Treat a DSN as opaque data; shell sourcing would interpret &, ?, $ and similar bytes.
    values = {}
    if path:
        for line in Path(path).read_text().splitlines():
            if line and not line.lstrip().startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


async def run(args):
    secret = load_secret_file(args.env_file)
    settings = Settings()
    settings = replace(settings, gemini_api_key=secret.get('GEMINI_API_KEY', settings.gemini_api_key),
                       groq_api_key=secret.get('GROQ_API_KEY', settings.groq_api_key))
    if args.gemini_model:
        settings = replace(settings, gemini_model=args.gemini_model)
    if args.groq_model:
        settings = replace(settings, groq_model=args.groq_model)
    if args.gemini_timeout_ms:
        settings = replace(settings, gemini_timeout_ms=args.gemini_timeout_ms)
    if args.groq_timeout_ms:
        settings = replace(settings, groq_timeout_ms=args.groq_timeout_ms)
    now = datetime.now(timezone.utc)
    if now >= datetime(2026, 12, 10, 16, tzinfo=timezone.utc):
        raise SystemExit('Contest freeze: no model/config mutation; live probe report not changed')
    sha = subprocess.run(['git', 'rev-parse', 'HEAD'], text=True, capture_output=True).stdout.strip() or None
    report = {'started': now.isoformat(), 'environment': 'live-provider-from-development-host', 'commit': sha,
              'compiler_version': COMPILER_VERSION, 'schema_hash': SCHEMA_HASH, 'registry_hash': REGISTRY_HASH,
              'instructions_hash': INSTRUCTIONS_HASH,
              'implementation_hashes': {name: sha256((Path(__file__).parents[1] / name).read_bytes()).hexdigest()
                  for name in ['app/compiler/__init__.py', 'app/compiler/providers.py', 'app/compiler/validation.py',
                               'app/compiler/schema.py', 'scripts/provider_smoke.py']},
              'api_revision': {'gemini': API_REVISION, 'groq': 'openai/v1'},
              'mocked': False, 'hosted_render_test': False, 'attempts': [],
              'settings_ms': {'gemini': settings.gemini_timeout_ms, 'groq': settings.groq_timeout_ms,
                              'compiler_total': settings.compiler_total_budget_ms, 'commit_reserve': 800},
              'gemini_thinking_level': args.gemini_thinking_level,
              'diagnostic_selected_cases': args.only_cases or None,
              'benchmark_intercase_delay_ms': args.intercase_delay_ms,
              'fault_injection': {'primary': args.inject_primary, 'real_groq_network': bool(args.inject_primary),
                                  'production_credentials_modified': False}}
    if args.cache_benchmark:
        return await run_cached(args, settings, report)
    providers = ['gemini', 'groq'] if args.provider == 'all' else [args.provider]
    async with httpx.AsyncClient(transport=InjectedPrimaryTransport(args.inject_primary, settings.gemini_timeout_ms / 1000) if args.inject_primary else httpx.AsyncHTTPTransport(retries=0), trust_env=False,
                                 event_hooks={'response': [response_observer(report, args.artifact_dir)]}) as client:
        for provider in providers:
            model = settings.gemini_model if provider == 'gemini' else settings.groq_model
            key = settings.gemini_api_key if provider == 'gemini' else settings.groq_api_key
            if not key:
                report['attempts'].append({'provider': provider, 'model': model, 'status': 'NOT_RUN', 'reason': 'missing_credential'})
                continue
            for case in selected_cases(args):
                entry = {'provider': provider, 'model': model, 'case': case['name'], 'rule_count': len(case['raw']['rules']),
                         'cache': 'cold-direct-no-cache', 'provider_attempts': 1, 'automatic_fallback': False,
                         'started': datetime.now(timezone.utc).isoformat(), 'input_characters': len(INSTRUCTIONS) + len(json.dumps(case['raw'])),
                         'input_tokens': None, 'output_tokens': None}
                started = time.monotonic()
                timeout = (settings.gemini_timeout_ms if provider == 'gemini' else settings.groq_timeout_ms) / 1000
                try:
                    async with asyncio.timeout(timeout):
                        configured = ThinkingProbeSettings(settings, args.gemini_thinking_level) if args.gemini_thinking_level else settings
                        generated = await request_provider(provider, configured, client, INSTRUCTIONS, case['raw'], timeout)
                        entry['schema_accepted'] = VALIDATOR.is_valid(generated)
                        if args.artifact_dir:
                            target = Path(args.artifact_dir) / (case['name'] + '-transport.json')
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_text(json.dumps({'source': case['raw'], 'expected': case['expected'],
                                'transport': generated}, ensure_ascii=False, indent=2) + '\n')
                            entry['transport_artifact'] = str(target)
                        compiled = lower_transport(generated, case['raw'])
                    actual = [{k: r[k] for k in ('when', 'then', 'stop')} for r in compiled['rules'] if r['enabled']]
                    entry.update(status='PASS' if exact_json(actual, case['expected']) else 'FAIL',
                                 schema_accepted=True, ast_golden_pass=exact_json(actual, case['expected']),
                                 node_count=sum(len(r['nodes']) for r in generated['rules']))
                    if args.artifact_dir and exact_json(actual, case['expected']):
                        # Contains only synthetic fixture rules/AST; never provider headers or credentials.
                        target = Path(args.artifact_dir) / (case['name'] + '.json')
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(json.dumps(compiled, ensure_ascii=False, indent=2) + '\n')
                        entry['artifact'] = str(target)
                except (ProviderFailure, InvalidArtifact, TimeoutError) as exc:
                    entry.update(status='FAIL', error=getattr(exc, 'category', type(exc).__name__),
                                 http_status=getattr(exc, 'status', None))
                    if isinstance(exc, InvalidArtifact):
                        entry['validation_error'] = str(exc)  # locally authored constant, never provider text
                entry['elapsed_ms'] = round((time.monotonic() - started) * 1000, 3)
                entry['finished'] = datetime.now(timezone.utc).isoformat()
                report['attempts'].append(entry)
                print(provider, model, case['name'], entry['status'], entry['elapsed_ms'], 'ms')
    report['finished'] = datetime.now(timezone.utc).isoformat()
    report['status'] = 'PASS' if report['attempts'] and all(x['status'] == 'PASS' for x in report['attempts']) else 'INCOMPLETE'
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', choices=['gemini', 'groq', 'all'], default='all')
    parser.add_argument('--env-file')
    parser.add_argument('--report', default='evidence/provider-benchmark.json')
    parser.add_argument('--fixture')
    parser.add_argument('--extended', action='store_true')
    parser.add_argument('--cache-benchmark', action='store_true')
    parser.add_argument('--only-cases')
    parser.add_argument('--queue-delay-ms', type=int, default=0)
    parser.add_argument('--intercase-delay-ms', type=int, default=0)
    parser.add_argument('--inject-primary', choices=['503', 'timeout'])
    parser.add_argument('--gemini-timeout-ms', type=int)
    parser.add_argument('--groq-timeout-ms', type=int)
    parser.add_argument('--artifact-dir')
    parser.add_argument('--gemini-model')
    parser.add_argument('--gemini-thinking-level', choices=['minimal','low','medium','high'])
    parser.add_argument('--groq-model')
    raise SystemExit(asyncio.run(run(parser.parse_args())))
