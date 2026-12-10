"""Two public endpoints; durable deterministic decisions with one ingress deadline."""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from app.db import PostgresRepository, canonical
from app.dispatcher import Dispatcher
from app.models import APIError
from app.settings import Settings
from app.validation import parse_json, validate_event

logger = logging.getLogger('night_watch')


def create_app(repository=None, compiler=None, settings=None):
    effective = settings or Settings()

    @asynccontextmanager
    async def lifespan(application):
        if repository is None:
            effective.validate(require_providers=effective.app_env == 'production')
        repo = repository or PostgresRepository(effective)
        await repo.start()
        if compiler is None:
            from app.compiler import Compiler
            active_compiler = Compiler(effective, repo)
        else:
            active_compiler = compiler
        dispatcher = Dispatcher(repo, active_compiler)
        application.state.repository = repo
        application.state.dispatcher = dispatcher
        try:
            await dispatcher.recover()
            application.state.ready = True
            yield
        finally:
            application.state.ready = False
            await dispatcher.close()
            if hasattr(active_compiler, 'close'):
                await active_compiler.close()
            await repo.close()

    application = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    application.state.ready = False

    @application.get('/health')
    async def health():
        if not application.state.ready:
            return JSONResponse({'error': 'NOT_READY'}, status_code=503)
        try:
            async with asyncio.timeout(1):
                await application.state.repository.pool.fetchval('SELECT 1')
        except Exception as exc:
            logger.warning('Health dependency failure: %s', type(exc).__name__)
            return JSONResponse({'error': 'NOT_READY'}, status_code=503)
        return {'status': 'ok'}

    @application.post('/decide')
    async def decide(request: Request):
        deadline = time.monotonic() + effective.request_deadline_ms / 1000
        if not application.state.ready:
            return JSONResponse({'error': 'NOT_READY'}, status_code=503)
        try:
            async with asyncio.timeout_at(deadline):
                event = validate_event(parse_json(await request.body()))
                result = await application.state.dispatcher.decide(event, deadline)
                return Response(content=canonical(result.body), status_code=result.status, media_type='application/json')
        except APIError as exc:
            return JSONResponse({'error': exc.code}, status_code=exc.status)
        except TimeoutError:
            logger.warning('Request deadline exhausted')
            return JSONResponse({'error': 'REQUEST_DEADLINE_EXCEEDED'}, status_code=503)
        except Exception as exc:
            # Exception text may contain credentials. Never return/log it.
            logger.error('Decision infrastructure failure: %s', type(exc).__name__)
            return JSONResponse({'error': 'SERVICE_UNAVAILABLE'}, status_code=503)

    return application


app = create_app()
