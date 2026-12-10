import httpx

from app.main import create_app
from tests.compiler_stubs import StubCompiler


async def test_health_exact_and_ready(repo):
    app = create_app(repository=repo, compiler=StubCompiler())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.get('/health')).status_code == 503
        async with app.router.lifespan_context(app):
            response = await client.get('/health')
            assert response.status_code == 200
            assert response.json() == {'status': 'ok'}
        assert (await client.get('/health')).status_code == 503
