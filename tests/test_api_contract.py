import asyncio
import uuid

import httpx
import pytest

from app.main import create_app
from app.settings import Settings
from app.validation import MONEY, SHAPES
from tests.builders import event
from tests.compiler_stubs import StubCompiler


@pytest.fixture
async def client(repo):
    app = create_app(repository=repo, compiler=StubCompiler(), settings=Settings(app_env='local'))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as c:
            yield c


async def begin(client):
    sid = 'api-' + uuid.uuid4().hex
    response = await client.post('/decide', json=event('SESSION_START', seq=1, sid=sid))
    assert response.status_code == 200
    return sid


@pytest.mark.parametrize('kind', SHAPES)
async def test_all_fifteen_event_types_over_http(client, kind):
    if kind == 'SESSION_START':
        response = await client.post('/decide', json=event(kind, seq=1, sid='api-' + uuid.uuid4().hex))
    else:
        sid = await begin(client)
        response = await client.post('/decide', json=event(kind, sid=sid))
    assert response.status_code == 200
    body = response.json()
    assert body['decision'] == ('APPROVE' if kind in MONEY else 'ACK')
    assert body['reason_codes'] == ['NONE']
    assert body['matched_rules'] == []
    assert body['actions'] == []
    if kind in MONEY:
        assert type(body['balance_after']) is int
        assert body['balance_after'] == (130 if kind in {'SALARY_CREDIT', 'REMITTANCE_IN'} else 70)
        assert body['explanation']
    else:
        assert body == {'decision': 'ACK', 'reason_codes': ['NONE'], 'matched_rules': [], 'actions': []}


@pytest.mark.parametrize('content', ['{', '[]', 'null', '"text"', '1', 'false', '{"x":Infinity}'])
async def test_malformed_wire_json(client, content):
    response = await client.post('/decide', content=content, headers={'content-type': 'application/json'})
    assert (response.status_code, response.json()) == (400, {'error': 'MALFORMED_JSON'})


async def test_http_error_shapes_and_invalid_does_not_consume(client):
    sid = await begin(client)
    original = event(sid=sid)
    for e, code in [(dict(original, amount=True), 'INVALID_FIELD'), (dict(original, amount=None), 'MISSING_FIELD'),
                    (dict(original, type='UNKNOWN'), 'UNKNOWN_TYPE'), (dict(original, account_id='X'), 'UNKNOWN_ACCOUNT'),
                    (dict(original, session_id='never-' + uuid.uuid4().hex), 'UNKNOWN_SESSION')]:
        response = await client.post('/decide', json=e)
        assert (response.status_code, response.json()) == (400, {'error': code})
    accepted = await client.post('/decide', json=original)
    assert accepted.status_code == 200
    assert accepted.json()['balance_after'] == 70
    mismatch = await client.post('/decide', json=dict(original, amount=31))
    assert (mismatch.status_code, mismatch.json()) == (409, {'error': 'PAYLOAD_MISMATCH'})
    replayed = await client.post('/decide', json=original)
    assert replayed.content == accepted.content


async def test_http_gap_stale_and_real_concurrent_requests(client):
    sid = await begin(client)
    task4 = asyncio.create_task(client.post('/decide', json=event(seq=4, sid=sid, amount=10)))
    await asyncio.sleep(.03)
    task3 = asyncio.create_task(client.post('/decide', json=event(seq=3, sid=sid, amount=10)))
    r2 = await client.post('/decide', json=event(seq=2, sid=sid, amount=10))
    r3, r4 = await asyncio.gather(task3, task4)
    assert [r.json()['balance_after'] for r in [r2, r3, r4]] == [90, 80, 70]
    r6 = await client.post('/decide', json=event(seq=6, sid=sid, amount=10))
    assert r6.json()['balance_after'] == 60
    late = await client.post('/decide', json=event(seq=5, sid=sid))
    assert (late.status_code, late.json()) == (409, {'error': 'STALE_SEQ'})


async def test_http_compile_failure_exact_replay(repo):
    compiler = StubCompiler(fail=True)
    app = create_app(repository=repo, compiler=compiler)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            e = event('SESSION_START', seq=1, sid='api-fail-' + uuid.uuid4().hex)
            first = await client.post('/decide', json=e)
            assert (first.status_code, first.json()) == (422, {'error': 'COMPILATION_FAILED'})
            assert (await client.post('/decide', json=e)).content == first.content
            assert compiler.calls == 1
            next_result = await client.post('/decide', json=event(sid=e['session_id']))
            assert next_result.json()['balance_after'] == 70
