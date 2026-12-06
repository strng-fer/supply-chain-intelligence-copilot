"""Roles, signed bearer tokens (DEC-007) and the authenticated-user value object."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import get_settings

TOKEN_SALT = "scic.auth.v1"


class Role(str, Enum):
    VIEWER = "VIEWER"
    ANALYST = "ANALYST"
    MANAGER = "MANAGER"
    ADMIN = "ADMIN"


ROLE_RANK: dict[str, int] = {Role.VIEWER.value: 1, Role.ANALYST.value: 2, Role.MANAGER.value: 3, Role.ADMIN.value: 4}


def role_at_least(role: str, minimum: Role | str) -> bool:
    minimum_value = minimum.value if isinstance(minimum, Role) else str(minimum)
    return ROLE_RANK.get(role, 0) >= ROLE_RANK[minimum_value]


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    display_name: str
    role: str

    def has_role(self, minimum: Role | str) -> bool:
        return role_at_least(self.role, minimum)

    def as_public(self) -> dict[str, Any]:
        return {"id": self.id, "username": self.username, "display_name": self.display_name, "role": self.role}


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt=TOKEN_SALT)


def create_access_token(user_id: int, username: str) -> str:
    return _serializer().dumps({"uid": int(user_id), "un": username})


def token_ttl_seconds() -> int:
    return max(60, int(get_settings().access_token_ttl_minutes) * 60)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Returns the payload, or None when the token is malformed, tampered or expired."""
    try:
        payload = _serializer().loads(token, max_age=token_ttl_seconds())
    except (SignatureExpired, BadSignature, ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("uid"), int) or not isinstance(payload.get("un"), str):
        return None
    return payload
