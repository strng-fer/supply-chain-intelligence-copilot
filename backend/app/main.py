"""FastAPI application. Run from backend/: ``uvicorn app.main:app``."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import build_api_router
from app.core.config import APP_VERSION, get_settings
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import REQUEST_ID_HEADER, RequestIdMiddleware
from app.db.session import dispose_engines

log = get_logger("app")


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    dispose_engines()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    settings.secret_key  # noqa: B018 - fail fast when a real key is required but missing

    app = FastAPI(
        title="Supply Chain Intelligence Copilot API",
        version=APP_VERSION,
        description="Synthetic demo data only. All KPIs are computed from analytics.* views (docs/CONTRACTS.md).",
        lifespan=_lifespan,
    )
    install_exception_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # bearer tokens, no cookies
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER, "Content-Disposition", "X-Report-Id"],
    )
    app.add_middleware(RequestIdMiddleware)  # outermost: every response carries X-Request-ID

    api_router, optional = build_api_router()
    app.include_router(api_router)
    app.state.optional_routers = optional
    log.info("app created", extra={"env": settings.app_env, "optional_routers": optional})
    return app


app = create_app()
