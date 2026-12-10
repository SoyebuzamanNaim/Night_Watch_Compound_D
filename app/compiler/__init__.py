"""Compile immutable rule artifacts; deterministic transaction processing never calls this module."""
import asyncio
import json
import logging
import time
from collections import OrderedDict, deque
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import httpx

from app.compiler.providers import ProviderFailure, request_provider
from app.compiler.schema import API_REVISION, SCHEMA_VERSION, TRANSPORT_SCHEMA
from app.compiler.validation import REGISTRY, REGISTRY_HASH, InvalidArtifact, lower_transport, validate_cached
from app.models import CompilationFailure

LOGGER = logging.getLogger(__name__)
COMPILER_VERSION = 'night-watch-compiler-2'
BASE_INSTRUCTIONS = (Path(__file__).parent / 'instructions.txt').read_text()
SCHEMA_HASH = sha256(json.dumps(TRANSPORT_SCHEMA, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
# Factor repeated semantic columns; expand refs to recover every original catalog row exactly.
FEATURE_COLUMNS = ['keyword', 'value_type', 'measure', 'history_event_types', 'group_key', 'filters',
                   'window_minutes', 'include_current_event', 'empty_value', 'value_path']
TYPE_SETS = {}
GROUP_KEYS = {}


def _ref(mapping, value, prefix):
    for key, stored in mapping.items():
        if stored == value:
            return key
    key = prefix + str(len(mapping))
    mapping[key] = value
    return key


def _feature_row(feature):
    row = []
    for key in FEATURE_COLUMNS:
        value = feature[key]
        if key == 'history_event_types':
            value = _ref(TYPE_SETS, value, 'T')
        elif key == 'group_key':
            value = _ref(GROUP_KEYS, [value['current'], value['history']], 'K')
        row.append(value)
    return row


FEATURE_ROWS = [_feature_row(f) for f in REGISTRY['features']]
BUILTIN_ROWS = [[b['keyword'], b['value_type'], _ref(TYPE_SETS, b['applies_to_event_types'], 'T'), b['expression']]
                for b in REGISTRY['builtins']]
COMPACT_REGISTRY = {
    'semantics': 'History is this session entire valid processed nonduplicate night, including declined events and events before rule updates; exclude pending/invalid/lost/duplicates. Features apply only to outgoing money reaching rules. Use ts, never received_at. Keys match strict JSON types; absent/null current key gives null, historical missing key never matches. Windows include both ends. Only rows marked include_current add current event once. Empty values follow row. Sums skip absent amount. Distinct measurements preserve JSON types. Latest means largest eligible earlier seq, then read field; null/missing latest value stays null, never fall back. Minutes-since floors elapsed seconds/60; first_seen_days uses Dhaka calendar dates. Integers exact, bool not number. Undefined facts/windows use __MISSING__, never a nearest alias. Facts include every enabled-rule dependency including after stop, exclude event paths/disabled-only. Ignore event paths outside catalog.',
    'event_fields': REGISTRY['explicit_event_fields'],
    'event_type_sets': TYPE_SETS,
    'group_keys': GROUP_KEYS,
    'builtin_columns': ['keyword', 'value_type', 'applies_to_event_types_ref', 'expression'],
    'builtins': BUILTIN_ROWS,
    'feature_columns': FEATURE_COLUMNS,
    'features': FEATURE_ROWS,
    'refs': 'Feature history_event_types and builtin applies_to_event_types_ref reference event_type_sets. Feature group_key references group_keys:[current path,historical path]. window_minutes:null means no age limit; numeric W means inclusive[current.ts-W,current.ts]. Filters all must hold. Other columns are literal JSON values.',
}

INSTRUCTIONS = BASE_INSTRUCTIONS + '\nCOMPLETE SEMANTIC KEYWORD REGISTRY (tabular rows use the listed columns):\n' + json.dumps(COMPACT_REGISTRY, ensure_ascii=False, separators=(',', ':'))
INSTRUCTIONS_HASH = sha256(INSTRUCTIONS.encode()).hexdigest()


@dataclass
class Flight:
    hard_deadline: float
    waiter_deadline: float
    waiters: int = 0
    task: asyncio.Task | None = None

    def remaining(self):
        return min(self.hard_deadline, self.waiter_deadline) - time.monotonic()


class Compiler:
    def __init__(self, settings, repository=None, http_client=None):
        self.settings = settings
        self.repository = repository
        self.client = http_client or httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(retries=0), trust_env=False)
        self.owns_client = http_client is None
        self.local_cache = OrderedDict()
        self.inflight = {}
        self.diagnostics = deque(maxlen=100)

    async def close(self):
        tasks = [flight.task for flight in self.inflight.values() if flight.task and not flight.task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self.owns_client:
            await self.client.aclose()

    def cache_key(self, raw):
        value = {'input': raw, 'compiler': COMPILER_VERSION, 'instructions': INSTRUCTIONS_HASH,
                 'schema_version': SCHEMA_VERSION, 'schema_hash': SCHEMA_HASH, 'registry_hash': REGISTRY_HASH,
                 'providers': ['gemini', 'groq'], 'models': [self.settings.gemini_model, self.settings.groq_model],
                 'api': {'gemini': ['v1beta/interactions', API_REVISION, 'stateless-json-schema',
                                    {'thinking_level': getattr(self.settings, 'gemini_thinking_level', None)}],
                         'groq': ['openai/v1/chat/completions', 'strict-json-schema', 'low', False]},
                 'timeouts_ms': [self.settings.compiler_total_budget_ms, self.settings.gemini_timeout_ms,
                                 self.settings.groq_timeout_ms], 'commit_reserve_ms': 800}
        return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

    def _remember(self, key, artifact):
        self.local_cache[key] = deepcopy(artifact)
        self.local_cache.move_to_end(key)
        while len(self.local_cache) > 128:
            self.local_cache.popitem(last=False)

    async def compile_ruleset(self, raw, deadline):
        # Each caller keeps its ingress deadline, even when sharing immutable work.
        remaining = deadline - time.monotonic() - .8
        if remaining <= 0:
            raise CompilationFailure('Compiler has no budget before commit reserve')
        key = self.cache_key(raw)
        if key in self.local_cache:
            try:
                artifact = validate_cached(self.local_cache[key], raw, key)
            except InvalidArtifact:
                del self.local_cache[key]
            else:
                self.local_cache.move_to_end(key)
                return artifact
        flight = self.inflight.get(key)
        if flight is None or (flight.task.done() and flight.task.cancelled()):
            now = time.monotonic()
            flight = Flight(now + self.settings.compiler_total_budget_ms / 1000, deadline - .8)
            self.inflight[key] = flight
            flight.task = asyncio.create_task(self._compile(raw, key, flight))
            # Consume a failure if every waiter disconnects before the task callback runs.
            def finish(task):
                if not task.cancelled():
                    task.exception()
                if self.inflight.get(key) is flight:
                    del self.inflight[key]
            flight.task.add_done_callback(finish)
        else:
            flight.waiter_deadline = max(flight.waiter_deadline, deadline - .8)
        flight.waiters += 1
        try:
            async with asyncio.timeout(remaining):
                return deepcopy(await asyncio.shield(flight.task))
        except TimeoutError:
            raise CompilationFailure('Compiler waiter deadline exhausted') from None
        finally:
            flight.waiters -= 1
            if flight.waiters == 0 and not flight.task.done():
                flight.task.cancel()

    async def _compile(self, raw, key, flight):
        if self.repository:
            try:
                async with asyncio.timeout(max(0, flight.remaining())):
                    cached = await self.repository.cache_get(key)
                if cached is not None:
                    artifact = validate_cached(cached, raw, key)
                    self._remember(key, artifact)
                    return artifact
            except Exception as exc:
                # Optional cache IO is not financial authority. Never log exception text.
                self.diagnostics.append({'provider': 'cache', 'error': type(exc).__name__})
        enabled = [r for r in raw['rules'] if r['enabled']]
        if not enabled:
            artifact = lower_transport({'rules': []}, raw)
            provider, model = 'local-empty', None
        else:
            artifact = None
            for provider, model, cap in [('gemini', self.settings.gemini_model, self.settings.gemini_timeout_ms),
                                         ('groq', self.settings.groq_model, self.settings.groq_timeout_ms)]:
                timeout = min(cap / 1000, flight.remaining())
                if timeout <= 0:
                    break
                started = time.monotonic()
                try:
                    async with asyncio.timeout(timeout):
                        transport = await request_provider(provider, self.settings, self.client, INSTRUCTIONS, raw, timeout)
                        artifact = lower_transport(transport, raw)
                    self.diagnostics.append({'provider': provider, 'model': model, 'status': 'PASS',
                                             'elapsed_ms': round((time.monotonic() - started) * 1000, 3)})
                    break
                except (ProviderFailure, InvalidArtifact, TimeoutError, RecursionError) as exc:
                    self.diagnostics.append({'provider': provider, 'model': model, 'status': 'FAIL',
                                             'error': getattr(exc, 'category', type(exc).__name__),
                                             'validation_error': str(exc) if isinstance(exc, InvalidArtifact) else None,
                                             'http_status': getattr(exc, 'status', None),
                                             'elapsed_ms': round((time.monotonic() - started) * 1000, 3)})
                    diagnostic = self.diagnostics[-1]
                    LOGGER.warning('Rule compiler attempt failed provider=%s model=%s category=%s http_status=%s validation=%s',
                                   provider, model, diagnostic['error'], diagnostic['http_status'],
                                   diagnostic['validation_error'])
            if artifact is None:
                raise CompilationFailure('Both compiler attempts failed or budget exhausted')
        artifact['_compiler'] = {'key': key, 'source_hash': sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True,
            separators=(',', ':')).encode()).hexdigest(), 'compiler_version': COMPILER_VERSION,
            'instructions_hash': INSTRUCTIONS_HASH, 'schema_hash': SCHEMA_HASH, 'registry_hash': REGISTRY_HASH,
            'provider': provider, 'model': model, 'gemini_api_revision': API_REVISION}
        if self.repository:
            try:
                async with asyncio.timeout(max(0, flight.remaining())):
                    stored = await self.repository.cache_put(key, artifact)
                artifact = validate_cached(stored, raw, key)
            except Exception as exc:
                self.diagnostics.append({'provider': 'cache', 'error': type(exc).__name__})
        self._remember(key, artifact)
        return deepcopy(artifact)
