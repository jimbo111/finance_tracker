"""Finance Tracker — FastAPI application entry point.

Wires together the async DB lifecycle, APScheduler, CORS middleware, and all
API routers.  Import this module (or point uvicorn at ``src.main:app``) to run
the service.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"

from src.db import init_db
from src.scheduler import configure_scheduler

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(application: FastAPI):  # type: ignore[type-arg]
    """Manage startup and shutdown side-effects.

    Startup:
        1. Create DB tables (idempotent).
        2. Start APScheduler.

    Shutdown:
        1. Gracefully shut down APScheduler (wait for running jobs).
    """
    # ---- startup ----
    log.info("app: initialising database")
    await init_db()
    log.info("app: database ready")

    scheduler = configure_scheduler()
    scheduler.start()
    log.info("app: scheduler started")

    # Store on app state so tests / health checks can inspect it
    application.state.scheduler = scheduler

    yield

    # ---- shutdown ----
    log.info("app: shutting down scheduler")
    scheduler.shutdown(wait=False)
    log.info("app: scheduler stopped")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        Fully configured :class:`FastAPI` instance ready to be served.
    """
    application = FastAPI(
        title="Finance Tracker",
        description=(
            "Real-time global finance monitoring engine — daily briefings,"
            " market data, macro indicators, risk signals, and trade metrics."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ------------------------------------------------------------------
    # CORS — allow all origins so web, mobile, and desktop clients work
    # ------------------------------------------------------------------
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,  # must be False when allow_origins=["*"]
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # Routers
    # ------------------------------------------------------------------
    from src.api.router import router as api_router  # noqa: PLC0415

    application.include_router(api_router)

    # ------------------------------------------------------------------
    # Static files — dashboard frontend
    # ------------------------------------------------------------------
    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static",
    )

    return application


app = create_app()


# ---------------------------------------------------------------------------
# Top-level utility endpoints (outside /api/v1 prefix)
# ---------------------------------------------------------------------------


@app.get("/dashboard", include_in_schema=False)
async def dashboard() -> FileResponse:
    """Serve the frontend dashboard SPA."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get(
    "/",
    summary="Service identity",
    tags=["Meta"],
    response_model=dict[str, Any],
)
async def root() -> dict[str, Any]:
    """Return basic service identity.

    Example response::

        {
          "name": "Finance Tracker",
          "version": "0.1.0",
          "status": "running"
        }
    """
    return {
        "name": "Finance Tracker",
        "version": "0.1.0",
        "status": "running",
    }


@app.get(
    "/health",
    summary="Health check",
    tags=["Meta"],
    response_model=dict[str, Any],
)
async def health(response: Response) -> dict[str, Any]:
    """Liveness / readiness probe.

    Verifies the DB is reachable with a lightweight ``SELECT 1``.  Returns
    HTTP 200 if healthy; HTTP 503 if the DB is unreachable.

    Example response::

        {
          "status": "ok",
          "db": "connected",
          "timestamp": "2026-03-17T06:30:00.000000+00:00"
        }
    """
    from sqlalchemy import text  # noqa: PLC0415

    from src.db.engine import AsyncSessionLocal  # noqa: PLC0415

    db_status = "connected"
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        log.warning("health: db probe failed — %s", exc)
        db_status = "error"

    if db_status != "connected":
        response.status_code = 503

    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "db": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
