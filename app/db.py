"""PostgreSQL snapshot+journal repository. All financial state and replies commit together."""
import asyncio
import json
import ssl
import sys
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import asyncpg

from app.models import APIError, ResponseRecord


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def connection_options(url, production=True):
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    mode = query.pop('sslmode', ['verify-full' if production else 'disable'])[0]
    ca = query.pop('sslrootcert', [None])[0]
    if production and (mode != 'verify-full' or parts.port != 5432):
        raise ValueError('Production requires Session pooler port 5432 and sslmode=verify-full')
    tls = ssl.create_default_context(cafile=ca) if mode == 'verify-full' else False
    clean = urlunsplit(parts._replace(query=urlencode(query, doseq=True)))
    return dict(dsn=clean, ssl=tls)


async def _init_connection(conn):
    await conn.set_type_codec('jsonb', encoder=canonical, decoder=json.loads, schema='pg_catalog')


class PostgresRepository:
    def __init__(self, settings):
        self.settings = settings
        self.pool = None
        self.pool_wait_ms = deque(maxlen=10000)

    @asynccontextmanager
    async def connection(self):
        started = time.monotonic()
        async with self.pool.acquire() as conn:
            self.pool_wait_ms.append((time.monotonic() - started) * 1000)
            yield conn

    async def _query(self, method, query, *args):
        async with self.connection() as conn:
            return await getattr(conn, method)(query, *args)

    async def start(self):
        if self.pool is not None:
            return
        options = connection_options(self.settings.database_url, self.settings.app_env == 'production')
        self.pool = await asyncpg.create_pool(**options, min_size=self.settings.db_pool_min_size,
                                             max_size=self.settings.db_pool_max_size,
                                             command_timeout=2, init=_init_connection)
        version = await self._query('fetchval', 'SELECT max(version) FROM night_watch.schema_version')
        if version != 1:
            await self.close()
            raise RuntimeError('Apply reviewed migrations before startup')

    async def close(self):
        if self.pool:
            await self.pool.close()
            self.pool = None

    async def load_session(self, sid):
        return await self._query('fetchval', 'SELECT state FROM night_watch.sessions WHERE session_id=$1', sid)

    async def get_event(self, sid, seq):
        row = await self._query('fetchrow', 'SELECT * FROM night_watch.events WHERE session_id=$1 AND seq=$2', sid, seq)
        return dict(row) if row else None

    async def pending(self):
        rows = await self._query('fetch', 'SELECT * FROM night_watch.events WHERE status IS NULL ORDER BY session_id,seq')
        return [dict(r) for r in rows]

    async def pending_for(self, sid):
        rows = await self._query('fetch', 'SELECT * FROM night_watch.events WHERE session_id=$1 AND status IS NULL ORDER BY seq', sid)
        return [dict(row) for row in rows]

    async def accept(self, event, deadline):
        payload = canonical(event)
        async with self.connection() as conn:
            async with conn.transaction():
                # Short transaction only: never await a provider or missing sequence here.
                row = await conn.fetchrow('''INSERT INTO night_watch.events(session_id,seq,payload,event,deadline)
                    VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING *''',
                    event['session_id'], event['seq'], payload, event, deadline)
                if row is None:
                    row = await conn.fetchrow('SELECT * FROM night_watch.events WHERE session_id=$1 AND seq=$2',
                                              event['session_id'], event['seq'])
                if row['payload'] != payload:
                    raise APIError(409, 'PAYLOAD_MISMATCH')
                return dict(row)

    async def commit(self, event, transition, expected_next):
        sid, seq = event['session_id'], event['seq']
        async with self.connection() as conn:
            async with conn.transaction():
                record = await conn.fetchrow('SELECT status,body FROM night_watch.events WHERE session_id=$1 AND seq=$2 FOR UPDATE', sid, seq)
                if record['status'] is not None:
                    return ResponseRecord(record['status'], record['body'])
                state = await conn.fetchrow('SELECT next_seq FROM night_watch.sessions WHERE session_id=$1 FOR UPDATE', sid)
                if state is None:
                    if event['type'] != 'SESSION_START' or seq != 1:
                        raise RuntimeError('Missing session at commit')
                    await conn.execute('INSERT INTO night_watch.sessions(session_id,state,next_seq) VALUES($1,$2,$3)', sid, transition.state, transition.state['next_seq'])
                else:
                    if state['next_seq'] != expected_next:
                        raise RuntimeError('Concurrent sequence advancement')
                    await conn.execute('UPDATE night_watch.sessions SET state=$2,next_seq=$3,updated_at=now() WHERE session_id=$1', sid, transition.state, transition.state['next_seq'])
                await conn.execute('UPDATE night_watch.events SET status=$3,body=$4 WHERE session_id=$1 AND seq=$2', sid, seq, transition.status, transition.body)
        return ResponseRecord(transition.status, transition.body)

    async def skip(self, sid, start, end):
        async with self.connection() as conn:
            async with conn.transaction():
                state = await conn.fetchval('SELECT state FROM night_watch.sessions WHERE session_id=$1 FOR UPDATE', sid)
                if state['next_seq'] != start:
                    raise RuntimeError('Concurrent skip advancement')
                state['skipped'].append([start, end])
                state.pop('gap', None)
                state['next_seq'] = end + 1
                await conn.execute('UPDATE night_watch.sessions SET state=$2,next_seq=$3 WHERE session_id=$1', sid, state, end + 1)
                return state

    async def set_gap(self, sid, expected, since):
        async with self.connection() as conn:
            async with conn.transaction():
                state = await conn.fetchval('SELECT state FROM night_watch.sessions WHERE session_id=$1 FOR UPDATE', sid)
                if state['next_seq'] != expected:
                    raise RuntimeError('Gap cursor changed')
                state['gap'] = {'expected': expected, 'since': since}
                await conn.execute('UPDATE night_watch.sessions SET state=$2 WHERE session_id=$1', sid, state)
                return state

    async def cache_get(self, key):
        return await self._query('fetchval', 'SELECT artifact FROM night_watch.compiled_cache WHERE key=$1', key)

    async def cache_put(self, key, artifact):
        # First valid interpretation wins; concurrent callers reuse it.
        return await self._query('fetchval', '''INSERT INTO night_watch.compiled_cache(key,artifact) VALUES($1,$2)
            ON CONFLICT(key) DO UPDATE SET key=EXCLUDED.key RETURNING artifact''', key, artifact)


async def migrate():
    from app.settings import Settings
    settings = Settings()
    settings.validate()
    conn = await asyncpg.connect(**connection_options(settings.database_url, settings.app_env == 'production'))
    try:
        async with conn.transaction():
            await conn.execute('SELECT pg_advisory_xact_lock(182935616)')
            await conn.execute((Path(__file__).parent.parent / 'migrations/001_initial.sql').read_text())
        print('Schema night_watch version 1 verified')
    finally:
        await conn.close()


if __name__ == '__main__':
    if sys.argv[1:] != ['migrate']:
        raise SystemExit('Usage: python -m app.db migrate')
    try:
        asyncio.run(migrate())
    except Exception as exc:
        # Driver exceptions may contain DSNs or credentials. Expose only class.
        raise SystemExit(f'Migration failed: {type(exc).__name__}; inspect secure local configuration') from None
