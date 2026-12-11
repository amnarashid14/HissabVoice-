
"""FastAPI application entrypoint and factory."""

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.database.connection import check_database_health, dispose_engine
from app.shared.schemas import HealthResponse

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    logger.info(
        "Starting Hissab Voice API",
        extra={"extra_fields": {"environment": settings.app_env}},
    )
    scheduler_task: asyncio.Task[None] | None = None
    if settings.scheduler_enabled and settings.app_env != "test":
        from app.database.connection import get_session_factory
        from app.modules.analytics.weekly import scheduler_loop

        scheduler_task = asyncio.create_task(
            scheduler_loop(
                get_session_factory(), interval_minutes=settings.scheduler_interval_minutes
            )
        )
    yield
    if scheduler_task is not None:
        scheduler_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await scheduler_task
    await dispose_engine()
    logger.info("Hissab Voice API shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Voice-enabled inventory management backend for Hissab Voice.",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next: object) -> Response:
        req_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response: Response = await call_next(request)  # type: ignore[operator]
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            request_id_ctx.reset(token)

        response.headers["X-Request-Id"] = req_id
        logger.info(
            "HTTP request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response

    register_exception_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    async def root_health() -> HealthResponse:
        """Top-level health probe for container orchestrators and load balancers."""
        db_ok = await check_database_health()
        return HealthResponse(
            status="ok" if db_ok else "degraded",
            environment=settings.app_env,
            database="connected" if db_ok else "unavailable",
        )

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
