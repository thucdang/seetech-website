import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import ai_studio, auth, automation, catalog, health, rfq
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.schemas.envelope import error_response
from app.services.ai_studio_service import run_ai_task_handler
from app.services.automation_service import run_scheduled_publisher
from app.services.rfq_service import OutboxDispatcher
from app.services.task_engine import TaskRunner

logger = logging.getLogger(__name__)
task_runner = TaskRunner()
outbox_dispatcher = OutboxDispatcher(worker_id=task_runner.worker_id)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.validate_production_safety()
    try:
        await task_runner.start()
        await outbox_dispatcher.start()
    except Exception as exc:
        logger.warning("TaskRunner/Outbox deferred startup (database may not be initialized yet): %s", exc)
    yield
    await outbox_dispatcher.stop()
    await task_runner.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="2.4.1",
        docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException):
        content = exc.detail if isinstance(exc.detail, dict) and "success" in exc.detail else error_response(
            "HTTP_ERROR", str(exc.detail)
        )
        return JSONResponse(status_code=exc.status_code, content=content)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(x) for x in err.get("loc", [])), "issue": err.get("msg", "Invalid input")}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_response("VALIDATION_FAILED", "Request payload failed schema validation.", details),
        )

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(catalog.public_router, prefix="/api/v1")
    app.include_router(catalog.admin_router, prefix="/api/v1")
    app.include_router(automation.router, prefix="/api/v1")
    app.include_router(ai_studio.router, prefix="/api/v1")
    app.include_router(rfq.public_router, prefix="/api/v1")
    app.include_router(rfq.admin_router, prefix="/api/v1")
    return app


async def _handle_scheduled_publish(_):
    async with get_session_factory()() as db:
        return await run_scheduled_publisher(db)


task_runner.register_handler("SCHEDULED_PUBLISH", _handle_scheduled_publish)
task_runner.register_handler("AI_PRODUCT_RESEARCH", run_ai_task_handler)
task_runner.register_handler("PDF_CHUNK_EXTRACTION", run_ai_task_handler)
task_runner.register_handler("ARTICLE_WRITER", run_ai_task_handler)


app = create_app()
