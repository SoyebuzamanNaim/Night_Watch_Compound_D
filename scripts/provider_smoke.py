"""Direct real-provider schema/golden probes, deliberately separate from mocked failover tests.

Run: python -m scripts.provider_smoke --provider gemini --env-file .env.secrets --report evidence/provider-gemini-live.json
No credential, request/response body or unsafe exception string is emitted.
"""
import argparse
import asyncio
import json
import subprocess
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.compiler import COMPILER_VERSION, INSTRUCTIONS, INSTRUCTIONS_HASH, SCHEMA_HASH
from app.compiler.providers import ProviderFailure, request_provider
from app.compiler.schema import API_REVISION
from app.compiler.validation import REGISTRY_HASH, InvalidArtifact, exact_json, lower_transport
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
    specifications = [
        ('If it is not the case that both the amount is at least 7 Taka and either the amount is less than 10 Taka or it is not the case that the amount equals 9 Taka, hold it as an account takeover and keep checking the rest.',
         {'not': {'all': [{'fact': 'event.amount', 'op': 'gte', 'value': 7},
                         {'any': [{'fact': 'event.amount', 'op': 'lt', 'value': 10},
                                  {'not': {'fact': 'event.amount', 'op': 'eq', 'value': 9}}]}]}},
         'HOLD', 'ACCOUNT_TAKEOVER'),
        ('If the memo contains any of these, ignoring case: "বোনাস", " Cash ", "", approve it with no fraud reason and keep checking the rest.',
         {'fact': 'event.memo', 'op': 'contains_any', 'value': ['বোনাস', ' Cash ', '']}, 'APPROVE', 'NONE'),
        ('If the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 17 minutes before this one is at least 2, decline it as mule activity and keep checking the rest.',
         {'fact': '__MISSING__', 'op': 'gte', 'value': 2}, 'DECLINE', 'MULE_ACTIVITY'),
        ('If whether the payee is new equals the number 1, decline it as card testing and keep checking the rest.',
         {'fact': 'counterparty.is_new', 'op': 'eq', 'value': 1}, 'DECLINE', 'CARD_TESTING'),
        ('If all of an empty list of conditions are met, which is always true, hold it as a dormant reactivation and keep checking the rest.',
         {'all': []}, 'HOLD', 'DORMANT_REACTIVATION'),
    ]
    rules, expected = [], []
    for index, (text, condition, decision, reason) in enumerate(specifications):
        rules.append({'id': f'extended-{index}', 'priority': index, 'enabled': True, 'text': text})
        expected.append({'when': condition, 'then': {'decision': decision, 'reason': reason, 'freeze': False}, 'stop': False})
    return [{'name': 'extended-five-rule-golden', 'raw': {'version': 'extended-v1',
             'default': {'decision': 'APPROVE', 'reason': 'NONE'}, 'rules': rules}, 'expected': expected}]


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
    now = datetime.now(timezone.utc)
    if now >= datetime(2026, 12, 10, 16, tzinfo=timezone.utc):
        raise SystemExit('Contest freeze: no model/config mutation; live probe report not changed')
    sha = subprocess.run(['git', 'rev-parse', 'HEAD'], text=True, capture_output=True).stdout.strip() or None
    report = {'started': now.isoformat(), 'environment': 'live-provider-from-development-host', 'commit': sha,
              'compiler_version': COMPILER_VERSION, 'schema_hash': SCHEMA_HASH, 'registry_hash': REGISTRY_HASH,
              'instructions_hash': INSTRUCTIONS_HASH, 'api_revision': {'gemini': API_REVISION, 'groq': 'openai/v1'},
              'mocked': False, 'hosted_render_test': False, 'attempts': []}
    providers = ['gemini', 'groq'] if args.provider == 'all' else [args.provider]
    async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(retries=0), trust_env=False) as client:
        for provider in providers:
            model = settings.gemini_model if provider == 'gemini' else settings.groq_model
            key = settings.gemini_api_key if provider == 'gemini' else settings.groq_api_key
            if not key:
                report['attempts'].append({'provider': provider, 'model': model, 'status': 'NOT_RUN', 'reason': 'missing_credential'})
                continue
            for case in corpus(args.fixture) + (extended_corpus() if args.extended else []):
                entry = {'provider': provider, 'model': model, 'case': case['name'], 'rule_count': len(case['raw']['rules']),
                         'cache': 'cold-direct-no-cache', 'provider_attempts': 1, 'automatic_fallback': False,
                         'started': datetime.now(timezone.utc).isoformat(), 'input_characters': len(INSTRUCTIONS) + len(json.dumps(case['raw'])),
                         'input_tokens': None, 'output_tokens': None}
                started = time.monotonic()
                timeout = (settings.gemini_timeout_ms if provider == 'gemini' else settings.groq_timeout_ms) / 1000
                try:
                    async with asyncio.timeout(timeout):
                        generated = await request_provider(provider, settings, client, INSTRUCTIONS, case['raw'], timeout)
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
                                 http_status=getattr(exc, 'status', None), schema_accepted=False)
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
    parser.add_argument('--artifact-dir')
    parser.add_argument('--gemini-model')
    parser.add_argument('--groq-model')
    raise SystemExit(asyncio.run(run(parser.parse_args())))
