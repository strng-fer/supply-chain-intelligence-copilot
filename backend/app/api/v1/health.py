from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import APP_VERSION
from app.core.logging import get_logger
from app.db.session import get_app_engine
from app.schemas.auth import HealthResponse

router = APIRouter(tags=["health"])
log = get_logger("health")


def db_is_up() -> bool:
    try:
        with get_app_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - any failure means "down"
        log.warning("database health check failed")
        return False


@router.get("/health", response_model=HealthResponse, summary="Liveness/readiness (public)")
def health() -> HealthResponse:
    up = db_is_up()
    return HealthResponse(status="ok" if up else "degraded", db="ok" if up else "down", version=APP_VERSION)
