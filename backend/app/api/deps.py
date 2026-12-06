"""FastAPI dependencies: DB session, authentication/RBAC, shared filters, pagination.

Public names (stable, used by the AI module routers):
    DbSession                 Annotated[Session, Depends(get_db)]
    get_current_user          -> CurrentUser (401 if missing/invalid)
    require_role(Role.X)      -> dependency returning CurrentUser (403 if below X)
    ViewerUser / AnalystUser / ManagerUser / AdminUser   Annotated shortcuts
    get_filters / FiltersDep  -> ResolvedFilters (validated, defaulted)
    pagination(sorts, default_sort, default_order) -> dependency returning Pagination
"""
# No `from __future__ import annotations`: the pagination closure's Query()
# annotations reference local variables and must be evaluated eagerly.

from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.analytics.filters import ResolvedFilters, resolve_filters
from app.analytics.query import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, Pagination, SortMap, fetch_one
from app.audit import record_event_now
from app.core.config import get_settings
from app.core.errors import forbidden, unauthorized, validation_error
from app.core.security import CurrentUser, Role, decode_access_token
from app.db.seed import DEMO_USERS
from app.db.session import get_db

DbSession = Annotated[Session, Depends(get_db)]
DEMO_USERNAMES = frozenset(u[0] for u in DEMO_USERS)

_bearer = HTTPBearer(auto_error=False, description="Bearer token from POST /api/v1/auth/login")


def demo_accounts_allowed() -> bool:
    return get_settings().is_development


def load_active_user(session: Session, user_id: int) -> dict | None:
    return fetch_one(
        session,
        "SELECT id, username, display_name, role, is_active FROM app.users WHERE id = :id",
        {"id": user_id},
    )


def get_current_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise unauthorized("Authentication required")
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise unauthorized("Invalid or expired token")
    row = load_active_user(session, payload["uid"])
    if row is None or not row["is_active"] or row["username"] != payload["un"]:
        raise unauthorized("Invalid or expired token")
    if row["username"] in DEMO_USERNAMES and not demo_accounts_allowed():
        raise unauthorized("Demo accounts are disabled outside development")
    return CurrentUser(id=row["id"], username=row["username"], display_name=row["display_name"], role=row["role"])


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_role(minimum: Role) -> Callable[..., CurrentUser]:
    """Dependency factory: authenticated user with role >= ``minimum`` (VIEWER < ANALYST < MANAGER < ADMIN)."""

    def dependency(user: CurrentUserDep) -> CurrentUser:
        if not user.has_role(minimum):
            record_event_now(event_type="auth.forbidden", user=user, action="authorize", status="denied",
                             details={"required_role": minimum.value})
            raise forbidden(f"Requires role {minimum.value} or higher", {"required_role": minimum.value})
        return user

    dependency.__name__ = f"require_{minimum.value.lower()}"
    return dependency


ViewerUser = Annotated[CurrentUser, Depends(require_role(Role.VIEWER))]
AnalystUser = Annotated[CurrentUser, Depends(require_role(Role.ANALYST))]
ManagerUser = Annotated[CurrentUser, Depends(require_role(Role.MANAGER))]
AdminUser = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]


# ------------------------------------------------------------------ filters

def get_filters(
    session: DbSession,
    date_from: Annotated[date | None, Query(description="Default AS_OF-29")] = None,
    date_to: Annotated[date | None, Query(description="Default AS_OF; span <= 120 days")] = None,
    region: Annotated[str | None, Query(max_length=64)] = None,
    warehouse_id: Annotated[str | None, Query(max_length=64)] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
) -> ResolvedFilters:
    return resolve_filters(session, date_from=date_from, date_to=date_to, region=region,
                           warehouse_id=warehouse_id, category=category)


FiltersDep = Annotated[ResolvedFilters, Depends(get_filters)]


# --------------------------------------------------------------- pagination

def pagination(sorts: SortMap, default_sort: str, default_order: Literal["asc", "desc"] = "asc") -> Callable[..., Pagination]:
    """Dependency factory with a per-endpoint sort allowlist. Unknown sort -> 422."""
    allowed = sorted(sorts)

    def dependency(
        page: Annotated[int, Query(ge=1, le=100_000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
        sort: Annotated[str | None, Query(max_length=64, description="One of: " + ", ".join(allowed))] = None,
        order: Annotated[Literal["asc", "desc"] | None, Query()] = None,
    ) -> Pagination:
        chosen = sort or default_sort
        if chosen not in sorts:
            raise validation_error(f"Unknown sort field: {chosen[:64]}", {"field": "sort", "allowed": allowed})
        return Pagination(page=page, page_size=page_size, sort=chosen, order=order or default_order)

    return dependency
