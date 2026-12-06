from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter

from app.analytics.query import fetch_one
from app.api.deps import DEMO_USERNAMES, CurrentUserDep, DbSession, demo_accounts_allowed
from app.audit import record_event, record_event_now
from app.core.errors import forbidden, unauthorized
from app.core.security import CurrentUser, create_access_token, token_ttl_seconds
from app.db.passwords import hash_password, verify_password
from app.schemas.auth import LoginRequest, LoginResponse, UserPublic
from app.schemas.common import ERROR_RESPONSES

router = APIRouter(prefix="/auth", tags=["auth"])

@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    # Verified when the username does not exist, so timing does not reveal valid usernames.
    return hash_password("scic-timing-equaliser", salt=b"\x00" * 16)


@router.post("/login", response_model=LoginResponse, responses=ERROR_RESPONSES, summary="Exchange credentials for a bearer token")
def login(body: LoginRequest, session: DbSession) -> LoginResponse:
    username = body.username.strip()
    if username in DEMO_USERNAMES and not demo_accounts_allowed():
        record_event_now(event_type="auth.login", username=username[:64], action="login", status="denied",
                         details={"reason": "demo_disabled"})
        raise forbidden("Demo accounts are disabled outside development (APP_ENV != development)")

    row = fetch_one(
        session,
        "SELECT id, username, display_name, role, password_hash, is_active FROM app.users WHERE username = :u",
        {"u": username},
    )
    ok = verify_password(body.password, row["password_hash"] if row else _dummy_hash())
    if row is None or not ok or not row["is_active"]:
        reason = "unknown_user" if row is None else ("inactive" if ok else "bad_password")
        record_event_now(event_type="auth.login", username=username[:64], user_id=row["id"] if row else None,
                         action="login", status="failure", details={"reason": reason})
        raise unauthorized("Invalid username or password")

    user = CurrentUser(id=row["id"], username=row["username"], display_name=row["display_name"], role=row["role"])
    record_event(session, event_type="auth.login", user=user, action="login", status="success")
    return LoginResponse(
        access_token=create_access_token(user.id, user.username),
        token_type="bearer",
        expires_in=token_ttl_seconds(),
        user=UserPublic(**user.as_public()),
    )


@router.get("/me", response_model=UserPublic, responses=ERROR_RESPONSES, summary="Current user")
def me(user: CurrentUserDep) -> UserPublic:
    return UserPublic(**user.as_public())
