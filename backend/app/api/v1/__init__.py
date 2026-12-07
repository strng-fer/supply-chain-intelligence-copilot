"""/api/v1 router.

Optional AI routers: ``app.api.v1.copilot`` and ``app.api.v1.knowledge`` (owned by
the AI module) are included only if they import cleanly and expose ``router``
(an ``APIRouter`` with its own prefix, e.g. ``/copilot``). A broken or missing
AI module never takes the dashboards down (KPI-010).
"""
from __future__ import annotations

import importlib

from fastapi import APIRouter

from app.api.v1 import admin, analytics, auth, health, llm_settings, recommendations, reports
from app.core.logging import get_logger

log = get_logger("api")
OPTIONAL_ROUTER_MODULES = ("copilot", "knowledge")


def build_api_router() -> tuple[APIRouter, list[str]]:
    api = APIRouter(prefix="/api/v1")
    for module in (health, auth, analytics, reports, recommendations, admin, llm_settings):
        api.include_router(module.router)
    loaded: list[str] = []
    for name in OPTIONAL_ROUTER_MODULES:
        try:
            module = importlib.import_module(f"app.api.v1.{name}")
        except ModuleNotFoundError as exc:
            if exc.name == f"app.api.v1.{name}":
                log.info("optional router not present", extra={"router": name})
            else:
                log.warning("optional router skipped (missing dependency)", extra={"router": name, "error": str(exc)})
            continue
        except Exception as exc:  # noqa: BLE001 - isolate AI module failures
            log.warning("optional router skipped (import error)", extra={"router": name, "error": repr(exc)})
            continue
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            api.include_router(router)
            loaded.append(name)
        else:
            log.warning("optional router module has no APIRouter `router`", extra={"router": name})
    return api, loaded
