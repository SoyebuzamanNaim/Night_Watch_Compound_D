import asyncio
import json
import time
from copy import deepcopy
from dataclasses import replace

import httpx
import pytest

from app.compiler import Compiler
from app.compiler.providers import ProviderFailure, gemini_text, groq_text
from app.models import CompilationFailure
from app.settings import Settings
from tests.test_compiler_validation import raw_rule, transport


class Cache:
    def __init__(self):
        self.data = {}

    async def cache_get(self, key):
        return deepcopy(self.data.get(key))

    async def cache_put(self, key, artifact):
        self.data.setdefault(key, deepcopy(artifact))
        return deepcopy(self.data[key])


def settings(**kwargs):
    return Settings(gemini_api_key='test-primary', groq_api_key='test-fallback', **kwargs)


def response(provider, artifact=None):
    text = json.dumps(transport() if artifact is None else artifact)
    if provider == 'gemini':
        return {'status': 'completed', 'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': text}]}]}
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': text}}]}


async def test_primary_success_has_no_fallback_and_warm_cache_no_io():
    calls = []
    async def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        assert body['store'] is False and 'tools' not in body and 'previous_interaction_id' not in body
        assert request.headers['Api-Revision'] == '2026-05-20'
        assert body['response_format']['mime_type'] == 'application/json'
        return httpx.Response(200, json=response('gemini'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        one = await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        two = await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert len(calls) == 1
    assert one == two and one is not two
    one['rules'][0]['when']['value'] = 99
    assert two['rules'][0]['when']['value'] == 7
    assert one['_compiler']['provider'] == 'gemini'


@pytest.mark.parametrize('fault', ['timeout', 'network', 429, 500, 503, 401, 404, 400, 'json', 'schema', 'semantic', 'incomplete', 'empty'])
async def test_every_primary_failure_class_uses_one_bounded_groq_attempt(fault):
    calls = []
    async def handler(request):
        provider = 'gemini' if 'googleapis' in request.url.host else 'groq'
        calls.append(provider)
        if provider == 'gemini':
            if fault == 'timeout':
                raise httpx.ReadTimeout('sensitive do not log')
            if fault == 'network':
                raise httpx.ConnectError('sensitive do not log')
            if type(fault) is int:
                return httpx.Response(fault, text='sensitive do not log')
            if fault == 'json':
                return httpx.Response(200, text='{')
            if fault == 'incomplete':
                return httpx.Response(200, json={'status': 'incomplete', 'steps': []})
            if fault == 'empty':
                return httpx.Response(200, json={'status': 'completed', 'steps': []})
            t = transport()
            if fault == 'schema':
                t['rules'][0]['nodes'][0]['op'] = 'regex'
            else:
                t['rules'][0]['nodes'][0]['value_json'] = '8'
            return httpx.Response(200, json=response('gemini', t))
        body = json.loads(request.content)
        assert body['response_format']['json_schema']['strict'] is True
        assert body['reasoning_effort'] == 'low' and body['include_reasoning'] is False
        assert 'reasoning_format' not in body and 'tools' not in body and body['stream'] is False
        return httpx.Response(200, json=response('groq'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        artifact = await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert calls == ['gemini', 'groq']
    assert artifact['_compiler']['provider'] == 'groq'
    assert 'sensitive' not in repr(compiler.diagnostics)


async def test_both_fail_and_failure_does_not_poison_global_cache():
    calls = []
    working = False
    async def handler(request):
        calls.append(request)
        return httpx.Response(200, json=response('gemini')) if working else httpx.Response(503)
    cache = Cache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), cache, client)
        with pytest.raises(CompilationFailure):
            await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        assert len(calls) == 2 and not cache.data
        working = True
        assert (await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3))['_compiler']['provider'] == 'gemini'
        assert len(calls) == 3


async def test_missing_credentials_fail_explicitly_without_network():
    async def handler(_):
        pytest.fail('Missing keys must not send an HTTP request')
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(Settings(gemini_api_key='', groq_api_key=''), Cache(), client)
        with pytest.raises(CompilationFailure):
            await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert [x['error'] for x in compiler.diagnostics] == ['missing_credential', 'missing_credential']


async def test_no_enabled_rules_is_local_with_full_metadata():
    async def handler(_):
        pytest.fail('Empty enabled ruleset must be local')
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(Settings(), Cache(), client)
        raw = raw_rule(enabled=False)
        assert (await compiler.compile_ruleset(raw, time.monotonic() + 7.3))['rules'] == raw['rules']
        raw['rules'] = []
        assert (await compiler.compile_ruleset(raw, time.monotonic() + 7.3))['rules'] == []


async def test_cache_identity_complete_input_and_configuration():
    async with httpx.AsyncClient() as client:
        compiler = Compiler(settings(), Cache(), client)
        base = raw_rule()
        keys = {compiler.cache_key(base)}
        for name, value in [('text', base['rules'][0]['text'] + ' '), ('priority', 4), ('enabled', False), ('id', 'other')]:
            modified = deepcopy(base)
            modified['rules'][0][name] = value
            keys.add(compiler.cache_key(modified))
        modified = deepcopy(base)
        modified['default']['decision'] = 'DECLINE'
        keys.add(compiler.cache_key(modified))
        different = Compiler(replace(settings(), gemini_model='different-model'), Cache(), client)
        keys.add(different.cache_key(base))
        assert len(keys) == 7


async def test_durable_cache_survives_new_compiler_instance_and_corrupt_cache_falls_back():
    calls = []
    async def handler(request):
        calls.append(request)
        return httpx.Response(200, json=response('gemini'))
    cache = Cache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), cache, client)
        one = await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        compiler2 = Compiler(settings(), cache, client)
        two = await compiler2.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        assert one == two and len(calls) == 1
        cache.data[compiler.cache_key(raw_rule())]['rules'][0]['when']['value'] = 8
        compiler3 = Compiler(settings(), cache, client)
        three = await compiler3.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        assert three['rules'][0]['when']['value'] == 7 and len(calls) == 2


async def test_concurrent_identical_compiles_singleflight_and_cancelled_waiter_isolated():
    calls = []
    async def handler(request):
        calls.append(request)
        await asyncio.sleep(.05)
        return httpx.Response(200, json=response('gemini'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        first = asyncio.create_task(compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3))
        second = asyncio.create_task(compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3))
        await asyncio.sleep(.01)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        actual = await second
    assert actual['rules'][0]['when']['value'] == 7 and len(calls) == 1
    await asyncio.sleep(0)
    assert not compiler.inflight


async def test_no_budget_does_not_start_provider():
    async def handler(_):
        pytest.fail('No provider fits the commit reserve')
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        with pytest.raises(CompilationFailure):
            await compiler.compile_ruleset(raw_rule(), time.monotonic() + .7)


async def test_shared_budget_accounts_for_elapsed_primary_not_fresh_fallback_budget():
    calls = []
    async def handler(request):
        calls.append(json.loads(request.content))
        await asyncio.sleep(.05)
        return httpx.Response(503)
    caps = settings(compiler_total_budget_ms=70, gemini_timeout_ms=50, groq_timeout_ms=50)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(caps, Cache(), client)
        started = time.monotonic()
        with pytest.raises(CompilationFailure):
            await compiler.compile_ruleset(raw_rule(), started + 7.3)
        elapsed = time.monotonic() - started
    assert len(calls) == 2
    assert elapsed < .15
    assert compiler.diagnostics[-1]['elapsed_ms'] < 40


@pytest.mark.parametrize('extract,data', [(gemini_text, {'status': 'incomplete'}),
                                         (gemini_text, {'status': 'completed', 'steps': []}),
                                         (groq_text, {'choices': []}),
                                         (groq_text, {'choices': [{'finish_reason': 'length', 'message': {'content': '{}'}}]})])
def test_provider_envelopes_do_not_parse_reasoning_or_incomplete_output(extract, data):
    with pytest.raises(ProviderFailure):
        extract(data)


async def test_fake_clock_gap_wait_and_fallback_share_ingress_deadline(monkeypatch):
    from types import SimpleNamespace

    import app.compiler as module
    now = [102.2]  # ingress at 100.0 followed by 2200ms queue/gap wait
    monkeypatch.setattr(module, 'time', SimpleNamespace(monotonic=lambda: now[0]))
    caps = []
    async def fake_request(provider, settings, client, instructions, raw, timeout):
        caps.append((provider, timeout))
        if provider == 'gemini':
            now[0] += 2.8
            raise ProviderFailure('timeout')
        now[0] += 1.0
        return transport()
    monkeypatch.setattr(module, 'request_provider', fake_request)
    async with httpx.AsyncClient() as client:
        compiler = Compiler(settings(gemini_timeout_ms=2800, groq_timeout_ms=2000), Cache(), client)
        actual = await compiler.compile_ruleset(raw_rule(), 107.3)
    assert actual['_compiler']['provider'] == 'groq'
    assert caps[0] == ('gemini', 2.8)
    assert caps[1][0] == 'groq' and caps[1][1] == pytest.approx(1.5)
    assert 107.3 - now[0] >= .8


async def test_expired_waiter_does_not_cancel_a_longer_eligible_waiter():
    calls = []
    async def handler(request):
        calls.append(request)
        await asyncio.sleep(.04)
        return httpx.Response(200, json=response('gemini'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        short = asyncio.create_task(compiler.compile_ruleset(raw_rule(), time.monotonic() + .81))
        long = asyncio.create_task(compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3))
        with pytest.raises(CompilationFailure):
            await short
        assert (await long)['rules'][0]['when']['value'] == 7
    assert len(calls) == 1


@pytest.mark.parametrize('corruption', [
    lambda a: a.update(_compiler='broken'),
    lambda a: a['rules'][0].pop('when'),
    lambda a: a['rules'][0].update(when={'not': None}),
    lambda a: a.update(rules=['broken']),
    lambda a: a['rules'][0].update(then=None),
])
async def test_corrupted_l1_is_evicted_and_recompiled_without_escaping(corruption):
    calls = []
    async def handler(request):
        calls.append(request)
        return httpx.Response(200, json=response('gemini'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), None, client)
        await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        key = compiler.cache_key(raw_rule())
        corruption(compiler.local_cache[key])
        actual = await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert actual['rules'][0]['when']['value'] == 7
    assert len(calls) == 2


@pytest.mark.parametrize('envelope', [
    {'status': 'completed', 'steps': ['x']},
    {'status': 'completed', 'steps': None},
    {'status': 'completed', 'steps': [{'type': 'model_output', 'content': ['x']}]},
    {'status': 'completed', 'steps': [{'type': 'model_output', 'content': None}]},
    {'status': 'completed', 'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': 7}]}]},
])
async def test_malformed_gemini_envelope_triggers_groq_instead_of_infrastructure_error(envelope):
    calls = []
    async def handler(request):
        provider = 'gemini' if 'googleapis' in request.url.host else 'groq'
        calls.append(provider)
        return httpx.Response(200, json=envelope if provider == 'gemini' else response('groq'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        actual = await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert calls == ['gemini', 'groq']
    assert actual['_compiler']['provider'] == 'groq'


async def test_failed_attempt_logs_only_safe_diagnostics(caplog):
    async def handler(request):
        if 'googleapis' in request.url.host:
            return httpx.Response(429, text='sensitive-provider-response-test-primary')
        return httpx.Response(200, json=response('groq'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        compiler = Compiler(settings(), Cache(), client)
        await compiler.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert 'provider=gemini' in caplog.text
    assert 'http_status=429' in caplog.text
    assert 'category=http_error' in caplog.text
    assert 'sensitive-provider-response' not in caplog.text
    assert 'test-primary' not in caplog.text and 'test-fallback' not in caplog.text


async def test_probe_fault_transport_intercepts_only_primary_and_forwards_groq():
    from scripts.provider_smoke import InjectedPrimaryTransport
    forwarded = []
    async def real_handler(request):
        forwarded.append(request.url.host)
        return httpx.Response(200, json={'result': 'synthetic'})
    transport = InjectedPrimaryTransport('503')
    await transport.real.aclose()
    transport.real = httpx.MockTransport(real_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        primary = await client.post('https://generativelanguage.googleapis.com/v1beta/interactions', json={})
        fallback = await client.post('https://api.groq.com/openai/v1/chat/completions', json={})
    assert primary.status_code == 503 and primary.extensions['nightwatch_injected'] is True
    assert fallback.status_code == 200
    assert forwarded == ['api.groq.com']


async def test_probe_observer_records_only_safe_quota_usage_and_synthetic_content(tmp_path):
    from scripts.provider_smoke import response_observer
    report = {}
    async def handler(_):
        return httpx.Response(200, headers={'x-ratelimit-limit-tokens': '8000', 'x-secret': 'private',
            'x-ratelimit-reset-tokens': 'key-should-not-be-logged'}, json={
            'choices': [{'message': {'content': '{"rules":[]}'}}], 'secret_extra': 'private',
            'usage': {'prompt_tokens': 4301, 'completion_tokens': 175, 'secret_extra': 'private'}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler),
            event_hooks={'response': [response_observer(report, tmp_path)]}) as client:
        await client.post('https://api.groq.com/openai/v1/chat/completions', headers={'Authorization': 'Bearer private'})
    observed = report['http_observations'][0]
    assert observed['usage'] == {'prompt_tokens': 4301, 'completion_tokens': 175}
    assert observed['rate_limits'] == {'x-ratelimit-limit-tokens': '8000'}
    assert 'private' not in repr(report)
    assert 'private' not in (tmp_path / 'provider-output-000.json').read_text()


async def test_probe_observer_whitelists_generation_error_code_without_saving_error_message(tmp_path):
    from scripts.provider_smoke import response_observer
    report = {}
    async def handler(_):
        return httpx.Response(400, json={'error': {'code': 'json_validate_failed',
            'message': 'private credential details', 'failed_generation': '{"rules":['}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler),
            event_hooks={'response': [response_observer(report, tmp_path)]}) as client:
        await client.post('https://api.groq.com/openai/v1/chat/completions')
    observed = report['http_observations'][0]
    assert observed['error_code'] == 'json_validate_failed'
    assert 'private' not in repr(report)
    assert 'private' not in (tmp_path / 'provider-failed-generation-000.json').read_text()


async def test_fake_clock_candidate_equal_caps_reserve_commit_after_realistic_gap(monkeypatch):
    from types import SimpleNamespace

    import app.compiler as module
    now = [101.5]  # ingress at100.0;1500ms ordering gap already elapsed
    monkeypatch.setattr(module, 'time', SimpleNamespace(monotonic=lambda: now[0]))
    calls = []
    async def fake_request(provider, settings, client, instructions, raw, timeout):
        calls.append((provider, timeout))
        if provider == 'gemini':
            now[0] += 2.5
            raise ProviderFailure('timeout')
        now[0] += 2.0
        return transport()
    monkeypatch.setattr(module, 'request_provider', fake_request)
    async with httpx.AsyncClient() as client:
        compiler = Compiler(settings(gemini_timeout_ms=2500, groq_timeout_ms=2500), Cache(), client)
        actual = await compiler.compile_ruleset(raw_rule(), 107.3)
    assert actual['_compiler']['provider'] == 'groq'
    assert calls == [('gemini', 2.5), ('groq', 2.5)]
    assert 107.3 - now[0] >= .8


async def test_explicit_supported_gemini_thinking_is_sent_and_part_of_cache_identity():
    from scripts.provider_smoke import ThinkingProbeSettings
    bodies = []
    async def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=response('gemini'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        base = settings(gemini_model='gemini-3.8-flash')
        low = ThinkingProbeSettings(base, 'low')
        default = Compiler(base, None, client)
        configured = Compiler(low, None, client)
        assert default.cache_key(raw_rule()) != configured.cache_key(raw_rule())
        await configured.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
        await default.compile_ruleset(raw_rule(), time.monotonic() + 7.3)
    assert bodies[0]['generation_config'] == {'thinking_level': 'low'}
    assert 'generation_config' not in bodies[1]
