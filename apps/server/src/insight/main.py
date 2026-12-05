from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from insight import __version__
from insight.core.config import Settings, get_settings
from insight.core.db import (
    check_database_connection,
    create_engine_from_settings,
    create_session_factory,
)
from insight.core.responses import FastOrjsonResponse
from insight.jobs.queue_state import BatchQueueStatus
from insight.modules.auth.router import auth_router, users_router
from insight.modules.projects.router import projects_router
from insight.schemas.common import LiveHealthResponse, ReadyHealthResponse


def _mount_spa_static(app: FastAPI, static_dir: Path) -> None:
    index_file = static_dir / "index.html"
    assets_dir = static_dir / "assets"
    if not index_file.is_file():
        return
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web-assets")

    resolved_root = static_dir.resolve()
    reserved_prefixes = ("api/", "health/", "v1/", "docs", "redoc", "openapi.json")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> FileResponse:
        if any(full_path == prefix or full_path.startswith(prefix) for prefix in reserved_prefixes):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

        if full_path:
            candidate = (resolved_root / full_path).resolve()
            if candidate.is_relative_to(resolved_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index_file)


def create_app(
    settings: Settings | None = None,
    *,
    engine: AsyncEngine | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    owns_engine = engine is None

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        db_engine = engine or create_engine_from_settings(cfg)
        application.state.settings = cfg
        application.state.engine = db_engine
        application.state.session_factory = session_factory or create_session_factory(db_engine)
        application.state.batch_queue = BatchQueueStatus(capacity=cfg.batch_queue_capacity)
        try:
            yield
        finally:
            if owns_engine:
                await db_engine.dispose()

    app = FastAPI(
        title=cfg.app_name,
        version=__version__,
        default_response_class=FastOrjsonResponse,
        lifespan=lifespan,
    )

    if cfg.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.get("/health/live", response_model=LiveHealthResponse, tags=["health"])
    async def health_live() -> LiveHealthResponse:
        return LiveHealthResponse(status="ok")

    @app.get("/health/ready", response_model=ReadyHealthResponse, tags=["health"])
    async def health_ready(request: Request) -> FastOrjsonResponse:
        db_ok = await check_database_connection(request.app.state.engine)
        queue: BatchQueueStatus = request.app.state.batch_queue
        ready = db_ok and queue.accepting_writes
        body = ReadyHealthResponse(
            status="ready" if ready else "not_ready",
            database="ok" if db_ok else "error",
            queue_depth=queue.depth,
            queue_capacity=queue.capacity,
            accepting_writes=queue.accepting_writes,
        )
        return FastOrjsonResponse(
            content=body.model_dump(),
            status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(projects_router)

    if cfg.static_dir:
        _mount_spa_static(app, Path(cfg.static_dir))

    return app


app = create_app()
