"""Runtime LLM model settings, encrypted provider keys, live model discovery, and health tests."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import ipaddress
import os
import time
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.providers.anthropic import ANTHROPIC_VERSION
from app.ai.providers.base import normalize_v1_base_url
from app.ai.settings import AIConfig, AIExtraSettings, PLACEHOLDER_PREFIX, ai_config, get_ai_extra
from app.audit import record_event
from app.core.config import Settings, get_settings
from app.core.errors import invalid_transition, validation_error
from app.core.logging import get_logger
from app.core.security import CurrentUser

log = get_logger("ai.model_settings")

DbHandle = Session | Connection

_ENC_DOMAIN = b"scic.llm_secret.enc.v1"
_MAC_DOMAIN = b"scic.llm_secret.mac.v1"
_TOKEN_PREFIX = "v1:"
_NONCE_LEN = 16
_TAG_LEN = 32
_EMBED_MARKERS = ("bge-", "embed", "rerank")
_EMBED_FAMILIES = {"bert", "nomic-bert"}
_OPENAI_NON_CHAT_MARKERS = (
    "whisper", "tts-", "dall-e", "embedding", "moderation", "babbage", "davinci",
    "omni-moderation", "sora", "gpt-image", "chatgpt-image",
)
_LOCAL_HOSTS = {"localhost", "host.docker.internal", "ollama"}


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    protocol: str
    default_base_url: str
    requires_api_key: bool
    suggested_models: tuple[str, ...]


PROVIDER_SPECS: dict[str, ProviderSpec] = {
    "ollama": ProviderSpec(
        id="ollama",
        label="Ollama (Lokal)",
        protocol="ollama",
        default_base_url="http://127.0.0.1:11434",
        requires_api_key=False,
        suggested_models=("qwen2.5:3b", "qwen2.5:7b", "llama3.2:3b", "mistral:7b"),
    ),
    "openai": ProviderSpec(
        id="openai",
        label="OpenAI (ChatGPT)",
        protocol="openai_compat",
        default_base_url="https://api.openai.com/v1",
        requires_api_key=True,
        suggested_models=("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"),
    ),
    "anthropic": ProviderSpec(
        id="anthropic",
        label="Anthropic (Claude)",
        protocol="anthropic",
        default_base_url="https://api.anthropic.com",
        requires_api_key=True,
        suggested_models=("claude-sonnet-4-5", "claude-haiku-4-5", "claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"),
    ),
    "deepseek": ProviderSpec(
        id="deepseek",
        label="DeepSeek",
        protocol="openai_compat",
        default_base_url="https://api.deepseek.com/v1",
        requires_api_key=True,
        suggested_models=("deepseek-chat", "deepseek-reasoner"),
    ),
    "openai_compat": ProviderSpec(
        id="openai_compat",
        label="OpenAI-Compatible (Custom / Gemini / OpenRouter / Groq)",
        protocol="openai_compat",
        default_base_url="https://openrouter.ai/api/v1",
        requires_api_key=True,
        suggested_models=("google/gemini-2.5-flash", "openai/gpt-4o-mini", "anthropic/claude-sonnet-4-5", "deepseek/deepseek-chat"),
    ),
}
SUPPORTED_PROVIDERS = tuple(PROVIDER_SPECS.keys())


def _get_spec(provider: str) -> ProviderSpec:
    key = (provider or "").strip().lower()
    spec = PROVIDER_SPECS.get(key)
    if spec is None:
        raise validation_error(f"Provider LLM tidak dikenal: {provider}", {"field": "provider"})
    return spec


def _host(url: str) -> str | None:
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if not parsed.hostname:
        return None
    return f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname


def _default_base_url(provider: str, settings: Settings) -> str:
    spec = _get_spec(provider)
    env_provider = (settings.llm_provider or "ollama").strip().lower()
    env_url = (settings.llm_base_url or "").strip().rstrip("/")
    if provider == env_provider and env_url:
        return env_url
    return spec.default_base_url


def _derive_keys(secret_key: str) -> tuple[bytes, bytes]:
    raw = secret_key.encode("utf-8")
    return (
        hmac.new(raw, _ENC_DOMAIN, hashlib.sha256).digest(),
        hmac.new(raw, _MAC_DOMAIN, hashlib.sha256).digest(),
    )


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    buf = bytearray()
    counter = 0
    while len(buf) < length:
        buf.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(buf[:length])


def encrypt_secret(plaintext: str, *, secret_key: str | None = None) -> str:
    key = secret_key if secret_key is not None else get_settings().secret_key
    enc_key, mac_key = _derive_keys(key)
    nonce = os.urandom(_NONCE_LEN)
    data = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, ks))
    tag = hmac.new(mac_key, b"v1" + nonce + ciphertext, hashlib.sha256).digest()
    return _TOKEN_PREFIX + base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")


def decrypt_secret(token: str | None, *, secret_key: str | None = None) -> str | None:
    if not token or not token.startswith(_TOKEN_PREFIX):
        return None
    try:
        blob = base64.urlsafe_b64decode(token[len(_TOKEN_PREFIX):].encode("ascii"))
    except (ValueError, binascii.Error):
        return None
    if len(blob) < _NONCE_LEN + _TAG_LEN:
        return None
    nonce = blob[:_NONCE_LEN]
    tag = blob[_NONCE_LEN:_NONCE_LEN + _TAG_LEN]
    ciphertext = blob[_NONCE_LEN + _TAG_LEN:]
    key = secret_key if secret_key is not None else get_settings().secret_key
    enc_key, mac_key = _derive_keys(key)
    expected = hmac.new(mac_key, b"v1" + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        return None
    ks = _keystream(enc_key, nonce, len(ciphertext))
    plain = bytes(a ^ b for a, b in zip(ciphertext, ks))
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError:
        return None


def mask_api_key(raw: str) -> str:
    cleaned = raw.strip()
    return f"****{cleaned[-4:]}" if len(cleaned) >= 6 else "****"


def validate_provider_base_url(provider: str, url: str) -> str:
    spec = _get_spec(provider)
    cleaned = (url or "").strip().rstrip("/")
    if not cleaned:
        raise validation_error("Base URL tidak boleh kosong.", {"field": "base_url"})
    if len(cleaned) > 500:
        raise validation_error("Base URL maksimal 500 karakter.", {"field": "base_url"})
    try:
        parsed = urlparse(cleaned)
    except ValueError as exc:
        raise validation_error("Format Base URL tidak valid.", {"field": "base_url"}) from exc
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise validation_error("Base URL harus diawali http:// atau https:// dengan host valid.", {"field": "base_url"})
    if parsed.username or parsed.password:
        raise validation_error("Base URL tidak boleh menyertakan kredensial user/password.", {"field": "base_url"})
    if parsed.query or parsed.fragment:
        raise validation_error("Base URL tidak boleh menyertakan query string atau fragment.", {"field": "base_url"})

    host = parsed.hostname.lower()
    is_local = host in _LOCAL_HOSTS or host.endswith(".local")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.is_link_local or ip.is_unspecified or ip.is_multicast:
            raise validation_error("Alamat IP endpoint tidak diizinkan.", {"field": "base_url"})
        is_local = is_local or ip.is_loopback or ip.is_private
    if spec.requires_api_key and scheme != "https" and not is_local:
        raise validation_error(
            "Gunakan HTTPS untuk endpoint eksternal yang mengirim API key.",
            {"field": "base_url"},
        )
    return f"{scheme}://{parsed.netloc}{parsed.path}".rstrip("/")


def _validate_model_id(model: str) -> str:
    cleaned = (model or "").strip()
    if not cleaned or len(cleaned) > 200 or cleaned.startswith(PLACEHOLDER_PREFIX) or any(c.isspace() for c in cleaned):
        raise validation_error("ID model tidak valid. Gunakan nama model yang valid tanpa spasi.", {"field": "model"})
    return cleaned


def _fetch_active_row(db: DbHandle) -> dict[str, Any] | None:
    row = db.execute(
        text(
            "SELECT s.provider, s.model, s.base_url, s.temperature, s.updated_at, u.username AS updated_by "
            "FROM app.llm_settings s "
            "LEFT JOIN app.users u ON u.id = s.updated_by "
            "WHERE s.id = 1"
        )
    ).mappings().first()
    return dict(row) if row is not None else None


def _fetch_credentials(db: DbHandle) -> dict[str, dict[str, Any]]:
    rows = db.execute(
        text("SELECT provider, base_url, api_key_ciphertext, api_key_hint FROM app.llm_provider_credentials")
    ).mappings().all()
    return {str(r["provider"]): dict(r) for r in rows}


def _env_key_for(provider: str, settings: Settings, extra: AIExtraSettings) -> str:
    env_provider = (settings.llm_provider or "ollama").strip().lower()
    if provider == env_provider:
        return extra.llm_api_key.get_secret_value().strip()
    return ""


def _resolve_api_key(
    provider: str,
    creds: dict[str, dict[str, Any]],
    settings: Settings,
    extra: AIExtraSettings,
    *,
    supplied_key: str | None = None,
) -> tuple[str, str]:
    if not _get_spec(provider).requires_api_key:
        return "", "none"
    if supplied_key is not None and supplied_key.strip():
        return supplied_key.strip(), "supplied"
    row = creds.get(provider)
    if row and row.get("api_key_ciphertext"):
        decrypted = decrypt_secret(row["api_key_ciphertext"], secret_key=settings.secret_key)
        if decrypted:
            return decrypted, "saved"
    env_key = _env_key_for(provider, settings, extra)
    if env_key:
        return env_key, "env"
    return "", "none"


def load_effective_ai_config(
    db: DbHandle,
    *,
    settings: Settings | None = None,
    extra: AIExtraSettings | None = None,
) -> AIConfig:
    """Resolve effective AIConfig from DB overrides + encrypted keys, falling back to .env."""
    s = settings or get_settings()
    x = extra or get_ai_extra()
    base_cfg = ai_config(settings=s, extra=x)

    try:
        active = _fetch_active_row(db)
        creds = _fetch_credentials(db)
    except SQLAlchemyError as exc:
        log.warning("failed reading runtime llm_settings; using .env defaults", extra={"error": type(exc).__name__})
        return base_cfg

    provider = str(active["provider"]).strip().lower() if active else base_cfg.llm_provider
    model = str(active["model"]) if active else base_cfg.llm_model
    base_url = str(active["base_url"]).rstrip("/") if active else base_cfg.llm_base_url
    temperature = float(active["temperature"]) if active else base_cfg.llm_temperature

    api_key = ""
    if provider in PROVIDER_SPECS:
        api_key, _ = _resolve_api_key(provider, creds, s, x)
    elif provider == base_cfg.llm_provider:
        api_key = base_cfg.llm_api_key

    return replace(
        base_cfg,
        llm_provider=provider,
        llm_model=model,
        llm_base_url=base_url,
        llm_temperature=temperature,
        llm_api_key=api_key,
    )


def get_llm_settings_view(db: DbHandle) -> dict[str, Any]:
    s = get_settings()
    x = get_ai_extra()
    base_cfg = ai_config(settings=s, extra=x)
    active_row = _fetch_active_row(db)
    creds = _fetch_credentials(db)

    if active_row:
        active_provider = str(active_row["provider"]).strip().lower()
        active_model = str(active_row["model"])
        active_base_url = str(active_row["base_url"]).rstrip("/")
        active_temp = float(active_row["temperature"])
        source = "database"
        updated_at = active_row["updated_at"]
        updated_by = active_row.get("updated_by")
    else:
        active_provider = base_cfg.llm_provider
        active_model = base_cfg.llm_model
        active_base_url = base_cfg.llm_base_url
        active_temp = base_cfg.llm_temperature
        source = "env"
        updated_at = None
        updated_by = None

    spec_active = PROVIDER_SPECS.get(active_provider)
    active_key, _ = _resolve_api_key(active_provider, creds, s, x) if spec_active else ("", "none")
    has_valid_model = bool(active_model) and not active_model.startswith(PLACEHOLDER_PREFIX)
    needs_key = spec_active.requires_api_key if spec_active else False
    active_configured = has_valid_model and (not needs_key or bool(active_key))

    providers_out: list[dict[str, Any]] = []
    for pid in SUPPORTED_PROVIDERS:
        spec = PROVIDER_SPECS[pid]
        cred = creds.get(pid)
        saved_base_url = str(cred["base_url"]).rstrip("/") if cred and cred.get("base_url") else None
        key_val, key_source = _resolve_api_key(pid, creds, s, x)
        hint = str(cred["api_key_hint"]) if key_source == "saved" and cred and cred.get("api_key_hint") else None
        providers_out.append({
            "id": spec.id,
            "label": spec.label,
            "protocol": spec.protocol,
            "default_base_url": _default_base_url(pid, s),
            "saved_base_url": saved_base_url,
            "requires_api_key": spec.requires_api_key,
            "has_api_key": bool(key_val),
            "api_key_source": key_source if key_source in ("saved", "env") else "none",
            "api_key_hint": hint,
            "suggested_models": list(spec.suggested_models),
        })

    return {
        "active": {
            "provider": active_provider if active_provider in PROVIDER_SPECS else "ollama",
            "provider_label": spec_active.label if spec_active else active_provider,
            "model": active_model,
            "base_url": active_base_url,
            "base_url_host": _host(active_base_url),
            "temperature": active_temp,
            "configured": active_configured,
            "source": source,
            "updated_at": updated_at,
            "updated_by": updated_by,
        },
        "env_defaults": {
            "provider": base_cfg.llm_provider,
            "model": base_cfg.llm_model,
            "base_url": base_cfg.llm_base_url,
            "temperature": base_cfg.llm_temperature,
            "configured": base_cfg.llm_configured,
        },
        "providers": providers_out,
        "embedding": {
            "provider": base_cfg.embedding_provider,
            "model": base_cfg.embedding_model,
            "configured": base_cfg.embedding_configured,
            "dimension": base_cfg.embedding_dim,
        },
    }


def save_llm_settings(
    session: Session,
    user: CurrentUser,
    *,
    provider: str,
    model: str,
    base_url: str | None,
    temperature: float,
    api_key: str | None,
    clear_api_key: bool,
) -> dict[str, Any]:
    s = get_settings()
    x = get_ai_extra()
    spec = _get_spec(provider)
    clean_model = _validate_model_id(model)

    creds = _fetch_credentials(session)
    existing_cred = creds.get(spec.id)
    fallback_url = (existing_cred or {}).get("base_url") or _default_base_url(spec.id, s)
    clean_url = validate_provider_base_url(spec.id, base_url if (base_url and base_url.strip()) else fallback_url)

    previous = _fetch_active_row(session)
    base_cfg = ai_config(settings=s, extra=x)
    prev_provider = previous["provider"] if previous else base_cfg.llm_provider
    prev_model = previous["model"] if previous else base_cfg.llm_model

    new_key = (api_key or "").strip()
    api_key_updated = False
    api_key_cleared = False

    if spec.requires_api_key:
        if new_key:
            ciphertext = encrypt_secret(new_key, secret_key=s.secret_key)
            hint = mask_api_key(new_key)
            session.execute(
                text(
                    "INSERT INTO app.llm_provider_credentials "
                    "(provider, base_url, api_key_ciphertext, api_key_hint, updated_by, updated_at) "
                    "VALUES (:p, :u, :c, :h, :uid, now()) "
                    "ON CONFLICT (provider) DO UPDATE SET "
                    "base_url = EXCLUDED.base_url, "
                    "api_key_ciphertext = EXCLUDED.api_key_ciphertext, "
                    "api_key_hint = EXCLUDED.api_key_hint, "
                    "updated_by = EXCLUDED.updated_by, "
                    "updated_at = now()"
                ),
                {"p": spec.id, "u": clean_url, "c": ciphertext, "h": hint, "uid": user.id},
            )
            api_key_updated = True
        elif clear_api_key:
            session.execute(
                text(
                    "INSERT INTO app.llm_provider_credentials "
                    "(provider, base_url, api_key_ciphertext, api_key_hint, updated_by, updated_at) "
                    "VALUES (:p, :u, NULL, NULL, :uid, now()) "
                    "ON CONFLICT (provider) DO UPDATE SET "
                    "base_url = EXCLUDED.base_url, "
                    "api_key_ciphertext = NULL, "
                    "api_key_hint = NULL, "
                    "updated_by = EXCLUDED.updated_by, "
                    "updated_at = now()"
                ),
                {"p": spec.id, "u": clean_url, "uid": user.id},
            )
            api_key_cleared = True
        else:
            session.execute(
                text(
                    "INSERT INTO app.llm_provider_credentials (provider, base_url, updated_by, updated_at) "
                    "VALUES (:p, :u, :uid, now()) "
                    "ON CONFLICT (provider) DO UPDATE SET "
                    "base_url = EXCLUDED.base_url, updated_by = EXCLUDED.updated_by, updated_at = now()"
                ),
                {"p": spec.id, "u": clean_url, "uid": user.id},
            )

        creds_after = _fetch_credentials(session)
        resolved_key, _ = _resolve_api_key(spec.id, creds_after, s, x)
        if not resolved_key:
            raise validation_error("Provider ini memerlukan API key. Masukkan API key terlebih dahulu.", {"field": "api_key"})

    session.execute(
        text(
            "INSERT INTO app.llm_settings (id, provider, model, base_url, temperature, updated_by, updated_at) "
            "VALUES (1, :p, :m, :u, :t, :uid, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "provider = EXCLUDED.provider, "
            "model = EXCLUDED.model, "
            "base_url = EXCLUDED.base_url, "
            "temperature = EXCLUDED.temperature, "
            "updated_by = EXCLUDED.updated_by, "
            "updated_at = now()"
        ),
        {"p": spec.id, "m": clean_model, "u": clean_url, "t": float(temperature), "uid": user.id},
    )

    record_event(
        session,
        event_type="ai.model_settings",
        user=user,
        resource="settings:llm",
        action="update",
        status="success",
        details={
            "previous_provider": prev_provider,
            "previous_model": prev_model,
            "provider": spec.id,
            "model": clean_model,
            "base_url_host": _host(clean_url),
            "temperature": float(temperature),
            "api_key_updated": api_key_updated,
            "api_key_cleared": api_key_cleared,
        },
    )
    return get_llm_settings_view(session)


def reset_llm_settings(session: Session, user: CurrentUser) -> dict[str, Any]:
    previous = _fetch_active_row(session)
    session.execute(text("DELETE FROM app.llm_settings WHERE id = 1"))
    record_event(
        session,
        event_type="ai.model_settings",
        user=user,
        resource="settings:llm",
        action="reset",
        status="success",
        details={
            "previous_provider": previous["provider"] if previous else None,
            "previous_model": previous["model"] if previous else None,
        },
    )
    return get_llm_settings_view(session)


def delete_provider_api_key(session: Session, user: CurrentUser, provider: str) -> dict[str, Any]:
    spec = _get_spec(provider)
    if not spec.requires_api_key:
        raise validation_error("Provider lokal tidak menyimpan API key.", {"field": "provider"})

    s = get_settings()
    x = get_ai_extra()
    active_row = _fetch_active_row(session)
    active_provider = active_row["provider"] if active_row else (s.llm_provider or "ollama").strip().lower()
    if active_provider == spec.id and not _env_key_for(spec.id, s, x):
        raise invalid_transition(
            "Provider ini sedang aktif. Pindah ke provider lain atau simpan API key baru sebelum menghapus key.",
            {"provider": spec.id},
        )

    session.execute(
        text(
            "UPDATE app.llm_provider_credentials "
            "SET api_key_ciphertext = NULL, api_key_hint = NULL, updated_by = :uid, updated_at = now() "
            "WHERE provider = :p"
        ),
        {"p": spec.id, "uid": user.id},
    )
    record_event(
        session,
        event_type="ai.model_settings",
        user=user,
        resource="settings:llm",
        action="delete_api_key",
        status="success",
        details={"provider": spec.id},
    )
    return get_llm_settings_view(session)


def _http_client(base_url: str, timeout: float, transport: httpx.BaseTransport | None) -> httpx.Client:
    kwargs: dict[str, Any] = {"base_url": base_url, "timeout": httpx.Timeout(timeout, connect=4.0)}
    if transport is not None:
        kwargs["transport"] = transport
    return httpx.Client(**kwargs)


def _provider_headers(spec: ProviderSpec, api_key: str) -> dict[str, str]:
    if spec.protocol == "anthropic":
        return {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION}
    if spec.requires_api_key:
        return {"Authorization": f"Bearer {api_key}"}
    return {}


def _provider_client_url(spec: ProviderSpec, clean_url: str) -> str:
    return clean_url if spec.protocol == "ollama" else normalize_v1_base_url(clean_url)


def _is_ollama_chat_model(item: dict[str, Any], name: str) -> bool:
    caps = item.get("capabilities")
    if isinstance(caps, list) and caps:
        cap_set = {str(c).lower() for c in caps}
        if "embedding" in cap_set and "completion" not in cap_set and "chat" not in cap_set:
            return False
    details = item.get("details") if isinstance(item.get("details"), dict) else {}
    family = str(details.get("family") or "").lower()
    if family in _EMBED_FAMILIES:
        return False
    lower_name = name.lower()
    return not any(marker in lower_name for marker in _EMBED_MARKERS)


def _extract_ollama_models(body: dict[str, Any]) -> list[dict[str, Any]]:
    raw_models = body.get("models")
    if not isinstance(raw_models, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_models:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("model") or "").strip()
        if not name or name in seen or not _is_ollama_chat_model(item, name):
            continue
        seen.add(name)
        details = item.get("details") if isinstance(item.get("details"), dict) else {}
        out.append({
            "id": name,
            "label": name,
            "parameter_size": details.get("parameter_size"),
            "family": details.get("family"),
            "size_bytes": item.get("size") if isinstance(item.get("size"), int) else None,
            "source": "live",
        })
    return out[:100]


def _extract_v1_models(provider: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    raw_models = body.get("data")
    if not isinstance(raw_models, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_models:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("id") or "").strip()
        if not mid or mid in seen:
            continue
        if provider == "openai" and any(m in mid.lower() for m in _OPENAI_NON_CHAT_MARKERS):
            continue
        seen.add(mid)
        label = str(item.get("display_name") or mid).strip() or mid
        out.append({
            "id": mid,
            "label": label,
            "parameter_size": None,
            "family": None,
            "size_bytes": None,
            "source": "live",
        })
    out.sort(key=lambda m: m["id"].lower())
    return out[:100]


def discover_provider_models(
    db: DbHandle,
    *,
    provider: str,
    base_url: str | None = None,
    api_key: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    s = get_settings()
    x = get_ai_extra()
    spec = _get_spec(provider)
    creds = _fetch_credentials(db)
    fallback_url = (creds.get(spec.id) or {}).get("base_url") or _default_base_url(spec.id, s)
    clean_url = validate_provider_base_url(spec.id, base_url if (base_url and base_url.strip()) else fallback_url)
    effective_key, _ = _resolve_api_key(spec.id, creds, s, x, supplied_key=api_key)

    if spec.requires_api_key and not effective_key:
        return {
            "provider": spec.id,
            "reachable": False,
            "models": [],
            "suggested_models": list(spec.suggested_models),
            "error": "Masukkan API key untuk memuat daftar model dari provider ini.",
        }

    client_url = _provider_client_url(spec, clean_url)
    path = "/api/tags" if spec.protocol == "ollama" else "/models"
    timeout = 5.0 if spec.protocol == "ollama" else 6.0
    headers = _provider_headers(spec, effective_key)

    try:
        with _http_client(client_url, timeout, transport) as client:
            resp = client.get(path, headers=headers)
    except httpx.TimeoutException:
        return {
            "provider": spec.id,
            "reachable": False,
            "models": [],
            "suggested_models": list(spec.suggested_models),
            "error": "Permintaan daftar model timeout. Pastikan server provider dapat diakses.",
        }
    except httpx.HTTPError:
        return {
            "provider": spec.id,
            "reachable": False,
            "models": [],
            "suggested_models": list(spec.suggested_models),
            "error": "Tidak dapat terhubung ke server provider.",
        }

    if resp.status_code in (401, 403):
        return {
            "provider": spec.id,
            "reachable": False,
            "models": [],
            "suggested_models": list(spec.suggested_models),
            "error": f"API key ditolak oleh provider (HTTP {resp.status_code}).",
        }
    if resp.status_code >= 400:
        return {
            "provider": spec.id,
            "reachable": False,
            "models": [],
            "suggested_models": list(spec.suggested_models),
            "error": f"Provider mengembalikan HTTP {resp.status_code} saat memuat model.",
        }

    try:
        payload = resp.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        return {
            "provider": spec.id,
            "reachable": False,
            "models": [],
            "suggested_models": list(spec.suggested_models),
            "error": "Respons daftar model bukan objek JSON yang valid.",
        }

    models = _extract_ollama_models(payload) if spec.protocol == "ollama" else _extract_v1_models(spec.id, payload)
    return {
        "provider": spec.id,
        "reachable": True,
        "models": models,
        "suggested_models": list(spec.suggested_models),
        "error": None,
    }


def _ollama_model_present(model: str, names: set[str]) -> bool:
    base = model.removesuffix(":latest")
    return model in names or f"{base}:latest" in names or base in names


def _ping_chat_endpoint(
    spec: ProviderSpec,
    client_url: str,
    model: str,
    headers: dict[str, str],
    transport: httpx.BaseTransport | None,
) -> tuple[bool, str, str]:
    if spec.protocol == "anthropic":
        path = "/messages"
        payload = {"model": model, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1,
                   "temperature": 0, "stream": False}
    else:
        path = "/chat/completions"
        payload = {"model": model, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1,
                   "temperature": 0, "stream": False}

    with _http_client(client_url, 10.0, transport) as client:
        resp = client.post(path, json=payload, headers={**headers, "content-type": "application/json"})

    if resp.status_code in (401, 403):
        return False, "auth_error", "API key tidak valid atau tidak memiliki izin."
    if resp.status_code == 200:
        return True, "connected", "Koneksi berhasil dan model merespons."
    if resp.status_code >= 500:
        return False, "provider_error", f"Server provider mengembalikan HTTP {resp.status_code}."
    return False, "model_not_found", f"Endpoint terhubung, namun model '{model}' tidak diterima (HTTP {resp.status_code})."


def test_provider_connection(
    session: Session,
    user: CurrentUser,
    *,
    provider: str,
    model: str,
    base_url: str | None = None,
    api_key: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    s = get_settings()
    x = get_ai_extra()
    spec = _get_spec(provider)
    clean_model = _validate_model_id(model)
    creds = _fetch_credentials(session)
    fallback_url = (creds.get(spec.id) or {}).get("base_url") or _default_base_url(spec.id, s)
    clean_url = validate_provider_base_url(spec.id, base_url if (base_url and base_url.strip()) else fallback_url)
    effective_key, _ = _resolve_api_key(spec.id, creds, s, x, supplied_key=api_key)

    started = time.perf_counter()
    ok = False
    status = "error"
    message = "Uji koneksi gagal."

    if spec.requires_api_key and not effective_key:
        status = "not_configured"
        message = "Provider ini memerlukan API key untuk diuji."
    else:
        client_url = _provider_client_url(spec, clean_url)
        headers = _provider_headers(spec, effective_key)
        path = "/api/tags" if spec.protocol == "ollama" else "/models"
        timeout = 5.0 if spec.protocol == "ollama" else 6.0
        try:
            with _http_client(client_url, timeout, transport) as client:
                resp = client.get(path, headers=headers)
            if resp.status_code == 200:
                body = resp.json()
                if not isinstance(body, dict):
                    status, message = "provider_error", "Respons server provider tidak valid."
                elif spec.protocol == "ollama":
                    names = {str(m.get("name") or "").strip() for m in (body.get("models") or []) if isinstance(m, dict)}
                    if _ollama_model_present(clean_model, names):
                        ok, status, message = True, "connected", "Koneksi Ollama berhasil dan model tersedia."
                    else:
                        ok, status = False, "model_not_found"
                        message = f"Ollama terhubung, tetapi model '{clean_model}' belum terpasang."
                else:
                    ids = {m["id"] for m in _extract_v1_models(spec.id, body)}
                    if clean_model in ids:
                        ok, status, message = True, "connected", "Koneksi berhasil dan model tersedia."
                    else:
                        ok, status = True, "connected_model_unverified"
                        message = (
                            "Koneksi dan API key valid, namun ID model tidak tercantum di daftar /models. "
                            "Pastikan ID model sesuai."
                        )
            elif resp.status_code in (401, 403):
                status, message = "auth_error", "API key tidak valid atau tidak memiliki izin."
            elif spec.protocol != "ollama" and resp.status_code in (404, 405):
                ok, status, message = _ping_chat_endpoint(spec, client_url, clean_model, headers, transport)
            else:
                status = "provider_error"
                message = f"Provider mengembalikan HTTP {resp.status_code}."
        except httpx.TimeoutException:
            status, message = "timeout", "Koneksi timeout saat menghubungi provider."
        except (httpx.HTTPError, ValueError):
            status, message = "unreachable", "Tidak dapat terhubung ke server provider."

    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    record_event(
        session,
        event_type="ai.model_settings",
        user=user,
        resource="settings:llm",
        action="test_connection",
        status="success" if ok else "failure",
        details={
            "provider": spec.id,
            "model": clean_model,
            "base_url_host": _host(clean_url),
            "result_status": status,
            "latency_ms": latency_ms,
        },
    )
    return {"ok": ok, "status": status, "message": message, "latency_ms": latency_ms}


def is_cfg_ready(cfg: AIConfig) -> bool:
    """True when model is configured and any required API key is present."""
    spec = PROVIDER_SPECS.get(cfg.llm_provider)
    needs_key = spec.requires_api_key if spec else False
    return cfg.llm_configured and (not needs_key or bool(cfg.llm_api_key))


__all__ = [
    "PROVIDER_SPECS",
    "SUPPORTED_PROVIDERS",
    "decrypt_secret",
    "delete_provider_api_key",
    "discover_provider_models",
    "encrypt_secret",
    "get_llm_settings_view",
    "is_cfg_ready",
    "load_effective_ai_config",
    "mask_api_key",
    "reset_llm_settings",
    "save_llm_settings",
    "test_provider_connection",
    "validate_provider_base_url",
]
