from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.db import PostgresRepository
from app.settings import Settings


def create_app(repository=None, compiler=None):
    @asynccontextmanager
    async def lifespan(application):
        settings = Settings()
        settings.validate()
        repo = repository or PostgresRepository(settings)
        await repo.start()
        application.state.repository = repo
        try:
            yield
        finally:
            await repo.close()

    application = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @application.get('/health')
    async def health():
        return {'status': 'ok'}

    @application.post('/decide')
    async def decide():
        return JSONResponse({'error': 'BOOTSTRAP_ONLY'}, status_code=503)

    return application


app = create_app()
