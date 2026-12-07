"""Structured JSON logging with secret redaction.

Never logs passwords, tokens, API keys or Authorization headers: keys matching
SENSITIVE_KEY are replaced, and bearer tokens / password=... fragments inside
messages are masked.
"""
from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

from app.core.context import get_request_id

# Key names whose last segment is sensitive (e.g. password, access_token, x-api-key);
# "token_count" or "tokens_used" are not masked.
SENSITIVE_KEY = re.compile(
    r"(^|[_-])(pass(word|wd)?|secret|secret_key|token|authorization|api[_-]?key|apikey|ciphertext|cookie|credentials?)$",
    re.I,
)
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")
_PROVIDER_KEY = re.compile(r"\b(sk-ant-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{16,})")
_KV_SECRET = re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key)\s*[=:]\s*[^\s,;&]+")
_URL_PASSWORD = re.compile(r"(://[^:/@\s]+:)[^@\s]+@")
REDACTED = "***"

# LogRecord attributes that are not user-supplied extras.
_STD_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime"}


def redact_text(text: str) -> str:
    text = _BEARER.sub("Bearer " + REDACTED, text)
    text = _PROVIDER_KEY.sub(REDACTED, text)
    text = _KV_SECRET.sub(lambda m: f"{m.group(1)}={REDACTED}", text)
    return _URL_PASSWORD.sub(lambda m: m.group(1) + REDACTED + "@", text)


def redact(value: Any, _depth: int = 0) -> Any:
    """Recursively mask sensitive keys and secret-looking substrings."""
    if _depth > 6:
        return REDACTED
    if isinstance(value, dict):
        return {
            k: (REDACTED if isinstance(k, str) and SENSITIVE_KEY.search(k) else redact(v, _depth + 1))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v, _depth + 1) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_text(record.getMessage()),
        }
        request_id = getattr(record, "request_id", None) or get_request_id()
        if request_id:
            payload["request_id"] = request_id
        extras = {k: v for k, v in record.__dict__.items() if k not in _STD_ATTRS and k != "request_id"}
        if extras:
            payload.update(redact(extras))
        if record.exc_info:
            # Server-side log only; never returned to clients.
            payload["exc"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)


_configured = False


def configure_logging(level: str = "INFO") -> None:
    """Attach one JSON handler to the `scic` logger tree (idempotent)."""
    global _configured
    logger = logging.getLogger("scic")
    logger.setLevel(level.upper() if isinstance(level, str) else level)
    if _configured:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False
    _configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"scic.{name}")
