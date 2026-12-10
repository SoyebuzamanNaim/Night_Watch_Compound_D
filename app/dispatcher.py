"""One sequencer per session; durable accepts and atomic financial/result commits."""
import asyncio
import time
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.db import canonical
from app.models import APIError, CompilationFailure, ResponseRecord, Transition
from app.validation import business_event, validate_references


@dataclass
class Pending:
    event: dict
    payload: str
    deadline: float
    accepted_at: datetime
    future: asyncio.Future
    gap_wait_ms: float = 0


@dataclass
class Runtime:
    state: dict | None = None
    initialized: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    wake: asyncio.Event = field(default_factory=asyncio.Event)
    pending: dict = field(default_factory=dict)
    runner: asyncio.Task | None = None
    gap_expected: int | None = None
    gap_deadline: float | None = None


class Dispatcher:
    def __init__(self, repository, compiler, clock=time.monotonic):
        self.repository = repository
        self.compiler = compiler
        self.sessions = {}
        self.clock = clock
        self.closed = False
        self.metrics = []

    async def recover(self):
        """Retain original ingress budgets; restart never grants a new request deadline."""
        for record in await self.repository.pending():
            sid = record['session_id']
            runtime = self.sessions.setdefault(sid, Runtime())
            async with runtime.lock:
                await self._initialize(sid, runtime)
                self._attach(runtime, record)
        for sid, runtime in self.sessions.items():
            self._start(sid, runtime)

    async def _initialize(self, sid, runtime):
        if not runtime.initialized:
            runtime.state = await self.repository.load_session(sid)
            # A processing failure may have detached every in-memory waiter. Restore
            # all durable accepts before deciding that any earlier slot is missing.
            for record in await self.repository.pending_for(sid):
                self._attach(runtime, record)
            runtime.initialized = True
            gap = (runtime.state or {}).get('gap')
            if gap:
                remaining = (datetime.fromisoformat(gap['since']) - datetime.now(timezone.utc)).total_seconds()
                runtime.gap_expected = gap['expected']
                runtime.gap_deadline = self.clock() + remaining + runtime.state['config']['gap_timeout_ms'] / 1000

    def _attach(self, runtime, record):
        seq = int(record['seq'])
        if seq not in runtime.pending:
            remaining = (record['deadline'] - datetime.now(timezone.utc)).total_seconds()
            future = asyncio.get_running_loop().create_future()
            # Recovering a request may have no original HTTP waiter. Consume errors safely.
            future.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
            runtime.pending[seq] = Pending(record['event'], record['payload'], self.clock() + remaining,
                                           record['accepted_at'], future)
        return runtime.pending[seq]

    def _start(self, sid, runtime):
        if runtime.runner is None or runtime.runner.done():
            runtime.runner = asyncio.create_task(self._run(sid, runtime))

    async def decide(self, event, deadline):
        if self.closed:
            raise RuntimeError('Dispatcher closed')
        sid, seq = event['session_id'], event['seq']
        runtime = self.sessions.setdefault(sid, Runtime())
        # Only enqueue/repository operations occur under this lock; never model/gap waits.
        async with runtime.lock:
            await self._initialize(sid, runtime)
            existing = await self.repository.get_event(sid, seq)
            if existing:
                if existing['payload'] != canonical(event):
                    raise APIError(409, 'PAYLOAD_MISMATCH')
                if existing['status'] is not None:
                    return ResponseRecord(existing['status'], existing['body'])
                pending = self._attach(runtime, existing)
            else:
                validate_references(event, runtime.state)
                expected = runtime.state['next_seq'] if runtime.state else 1
                if seq < expected:
                    raise APIError(409, 'STALE_SEQ')
                wall_deadline = datetime.now(timezone.utc) + timedelta(seconds=max(0, deadline - self.clock()))
                record = await self.repository.accept(event, wall_deadline)
                if record['status'] is not None:
                    return ResponseRecord(record['status'], record['body'])
                pending = self._attach(runtime, record)
            runtime.wake.set()
            self._start(sid, runtime)
        # Caller cancellation never cancels a result shared by other duplicates.
        async with asyncio.timeout_at(deadline):
            return await asyncio.shield(pending.future)

    async def _run(self, sid, runtime):
        try:
            while not self.closed:
                async with runtime.lock:
                    if not runtime.pending:
                        runtime.runner = None
                        return
                    expected = runtime.state['next_seq'] if runtime.state else 1
                    pending = runtime.pending.get(expected)
                    runtime.wake.clear()
                    if pending is None:
                        # A cancelled enqueue may have committed acceptance before
                        # attaching its future. PostgreSQL defines whether a slot exists.
                        for record in await self.repository.pending_for(sid):
                            self._attach(runtime, record)
                        pending = runtime.pending.get(expected)
                    if pending is None:
                        first = min(runtime.pending)
                        if first < expected:
                            raise RuntimeError('Pending event behind committed cursor')
                        if runtime.gap_expected != expected:
                            runtime.gap_expected = expected
                            runtime.gap_deadline = self.clock() + runtime.state['config']['gap_timeout_ms'] / 1000
                            since = datetime.now(timezone.utc).isoformat()
                            runtime.state = await self.repository.set_gap(sid, expected, since)
                        wait = max(0, runtime.gap_deadline - self.clock())
                    else:
                        runtime.gap_expected = None
                        runtime.gap_deadline = None
                        wait = None
                if pending is None:
                    if wait > 0:
                        gap_started = self.clock()
                        try:
                            await asyncio.wait_for(runtime.wake.wait(), timeout=wait)
                            continue
                        except TimeoutError:
                            pass
                        finally:
                            elapsed_gap_ms = (self.clock() - gap_started) * 1000
                            for buffered in runtime.pending.values():
                                age_ms = (datetime.now(timezone.utc) - buffered.accepted_at).total_seconds() * 1000
                                buffered.gap_wait_ms += min(elapsed_gap_ms, max(0, age_ms))
                    async with runtime.lock:
                        expected_now = runtime.state['next_seq']
                        # Recheck durable accepts immediately before declaring a gap.
                        for record in await self.repository.pending_for(sid):
                            self._attach(runtime, record)
                        if expected_now in runtime.pending:
                            continue
                        end = min(runtime.pending) - 1
                        runtime.state = await self.repository.skip(sid, expected_now, end)
                        runtime.gap_expected = None
                        runtime.gap_deadline = None
                    continue
                started = self.clock()
                event = pending.event
                compiled = None
                failed = False
                compile_ms = 0
                if event['type'] in {'SESSION_START', 'RULES_UPDATE'}:
                    source = event['config']['rules'] if event['type'] == 'SESSION_START' else event['rules']
                    try:
                        before_compile = self.clock()
                        compiled = await self.compiler.compile_ruleset(source, pending.deadline)
                    except CompilationFailure:
                        failed = True
                    compile_ms = (self.clock() - before_compile) * 1000
                from app.ledger import apply_event
                state = deepcopy(runtime.state)
                if state:
                    state.pop('gap', None)
                rules_bearing = event['type'] in {'SESSION_START', 'RULES_UPDATE'}

                def expired_transition():
                    if rules_bearing:
                        return apply_event(state, business_event(event), compilation_failed=True)
                    expired = deepcopy(state)
                    expired['next_seq'] = event['seq'] + 1
                    expired['skipped'].append([event['seq'], event['seq']])
                    return Transition(expired, 503, {'error': 'REQUEST_DEADLINE_EXCEEDED'})

                if self.clock() >= pending.deadline - .1:
                    transition = expired_transition()
                else:
                    transition = apply_event(state, business_event(event), compiled=compiled, compilation_failed=failed)
                    # Pure engine work is synchronous and can exhaust the budget on
                    # constrained hardware; discard its speculative money effects.
                    if self.clock() >= pending.deadline - .1:
                        transition = expired_transition()
                before_commit = self.clock()
                uncertain = False
                try:
                    # Reserve transport time inside the ingress deadline. A DB cancellation
                    # can have an uncertain outcome, so always reread rather than reapply.
                    async with asyncio.timeout(.5 if transition.status != 200 else pending.deadline - self.clock()):
                        result = await self.repository.commit(event, transition, expected)
                except Exception:
                    uncertain = True
                    stored = await self.repository.get_event(sid, event['seq'])
                    if not stored or stored['status'] is None:
                        raise
                    result = ResponseRecord(stored['status'], stored['body'])
                # Successful commit owns the detached snapshot on this single worker.
                # Reread only after an uncertain commit, never add a normal post-debit wait.
                committed_state = await self.repository.load_session(sid) if uncertain else transition.state
                async with runtime.lock:
                    runtime.state = committed_state
                    runtime.pending.pop(event['seq'], None)
                    if not pending.future.done():
                        pending.future.set_result(result)
                self.metrics.append({'session_id': sid, 'seq': event['seq'], 'compiler_ms': compile_ms,
                                     'queue_ms': max(0, (datetime.now(timezone.utc) - pending.accepted_at).total_seconds() * 1000 - (self.clock() - started) * 1000),
                                     'gap_wait_ms': pending.gap_wait_ms,
                                     'engine_ms': max(0, (before_commit - started) * 1000 - compile_ms),
                                     'commit_ms': (self.clock() - before_commit) * 1000,
                                     'engine_and_compile_ms': (before_commit - started) * 1000,
                                     'ingress_to_commit_ms': (datetime.now(timezone.utc) - pending.accepted_at).total_seconds() * 1000})
                if len(self.metrics) > 1000:
                    del self.metrics[:500]
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Leave durable pending records for retry/recovery; speculative state was detached.
            async with runtime.lock:
                runtime.initialized = False
                for pending in runtime.pending.values():
                    if not pending.future.done():
                        pending.future.set_exception(RuntimeError(f'Processing failed: {type(exc).__name__}'))
                runtime.pending.clear()
                runtime.runner = None

    async def close(self):
        self.closed = True
        tasks = [r.runner for r in self.sessions.values() if r.runner is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
