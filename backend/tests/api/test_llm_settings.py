"""Runtime LLM model settings, RBAC, encryption, discovery, and connection tests."""
from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import create_engine

from app.ai.model_settings import (
    decrypt_secret,
    discover_provider_models,
    encrypt_secret,
    load_effective_ai_config,
    test_provider_connection as check_provider_connection,
    validate_provider_base_url,
)
from app.ai.providers import AnthropicChatModel, OpenAICompatChatModel, build_chat_model
from app.core.errors import ApiError
from app.core.security import CurrentUser
from app.db.session import get_app_engine
from app.db.urls import with_database

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def _clean_llm_tables(db):
    db.execute("DELETE FROM app.llm_settings")
    db.execute("DELETE FROM app.llm_provider_credentials")
    yield
    db.execute("DELETE FROM app.llm_settings")
    db.execute("DELETE FROM app.llm_provider_credentials")


def test_secret_encryption_roundtrip_and_tamper():
    secret = "sk-ant-api03-demo-secret-value-9876"
    token = encrypt_secret(secret, secret_key="unit-test-secret-key")
    assert token.startswith("v1:") and secret not in token
    assert decrypt_secret(token, secret_key="unit-test-secret-key") == secret
    assert decrypt_secret(token, secret_key="wrong-key") is None
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    assert decrypt_secret(tampered, secret_key="unit-test-secret-key") is None


@pytest.mark.parametrize("bad_url", [
    "",
    "ftp://api.openai.com/v1",
    "http://169.254.169.254/latest/meta-data",
    "http://0.0.0.0:8000",
    "https://user:pass@api.openai.com/v1",
    "http://api.openai.com/v1",
    "https://api.openai.com/v1?x=1",
])
def test_validate_provider_base_url_rejects_unsafe_urls(bad_url):
    with pytest.raises(ApiError) as exc:
        validate_provider_base_url("openai", bad_url)
    assert exc.value.status_code == 422


def test_validate_provider_base_url_allows_local_http_and_external_https():
    assert validate_provider_base_url("ollama", "http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert validate_provider_base_url("openai_compat", "http://127.0.0.1:1234/v1") == "http://127.0.0.1:1234/v1"
    assert (
        validate_provider_base_url("openai_compat", "https://generativelanguage.googleapis.com/v1beta/openai/")
        == "https://generativelanguage.googleapis.com/v1beta/openai"
    )


def test_llm_settings_rbac(client, auth):
    assert client.get("/api/v1/settings/llm").status_code == 401
    assert client.get("/api/v1/copilot/model").status_code == 401

    for role in ("viewer", "analyst"):
        h = auth(role)
        assert client.get("/api/v1/settings/llm", headers=h).status_code == 403
        assert client.put(
            "/api/v1/settings/llm",
            headers=h,
            json={"provider": "ollama", "model": "qwen2.5:3b", "temperature": 0.1},
        ).status_code == 403
        assert client.post("/api/v1/settings/llm/reset", headers=h).status_code == 403
        assert client.delete("/api/v1/settings/llm/providers/openai/key", headers=h).status_code == 403
        assert client.post("/api/v1/settings/llm/models", headers=h, json={"provider": "ollama"}).status_code == 403
        assert client.post(
            "/api/v1/settings/llm/test",
            headers=h,
            json={"provider": "ollama", "model": "qwen2.5:3b"},
        ).status_code == 403

    assert client.get("/api/v1/copilot/model", headers=auth("viewer")).status_code == 403
    assert client.get("/api/v1/copilot/model", headers=auth("analyst")).status_code == 200
    assert client.get("/api/v1/settings/llm", headers=auth("manager")).status_code == 200
    assert client.get("/api/v1/settings/llm", headers=auth("admin")).status_code == 200


def test_manager_can_save_provider_key_switch_models_and_never_leak_secret(client, auth, db, api_db_admin_url):
    secret = "sk-proj-secret-manager-demo-123456"
    mgr = auth("manager")
    adm = auth("admin")
    ana = auth("analyst")

    r = client.put(
        "/api/v1/settings/llm",
        headers=mgr,
        json={
            "provider": "openai",
            "model": "gpt-4o-mini",
            "base_url": "https://api.openai.com/v1",
            "temperature": 0.2,
            "api_key": secret,
        },
    )
    assert r.status_code == 200, r.text
    assert secret not in r.text
    body = r.json()
    assert body["active"]["provider"] == "openai"
    assert body["active"]["model"] == "gpt-4o-mini"
    assert body["active"]["source"] == "database"
    assert body["active"]["configured"] is True
    assert body["active"]["updated_by"] == "manager"

    openai_opt = next(p for p in body["providers"] if p["id"] == "openai")
    assert openai_opt["has_api_key"] is True
    assert openai_opt["api_key_source"] == "saved"
    assert openai_opt["api_key_hint"] == "****3456"

    # Ciphertext stored in DB is not plaintext.
    cred = db.execute("SELECT api_key_ciphertext, api_key_hint FROM app.llm_provider_credentials WHERE provider = 'openai'").fetchone()
    assert cred["api_key_ciphertext"].startswith("v1:") and secret not in cred["api_key_ciphertext"]
    assert cred["api_key_hint"] == "****3456"

    # Update model on same provider without re-entering API key -> preserves key.
    r2 = client.put(
        "/api/v1/settings/llm",
        headers=mgr,
        json={"provider": "openai", "model": "gpt-4o", "temperature": 0.1},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["active"]["model"] == "gpt-4o"
    assert secret not in r2.text

    # /admin/system and /copilot/model reflect the DB override without exposing keys.
    sys_r = client.get("/api/v1/admin/system", headers=adm)
    assert sys_r.status_code == 200 and secret not in sys_r.text
    assert sys_r.json()["llm"]["provider"] == "openai" and sys_r.json()["llm"]["model"] == "gpt-4o"

    cm = client.get("/api/v1/copilot/model", headers=ana)
    assert cm.status_code == 200
    assert cm.json() == {"provider": "openai", "model": "gpt-4o", "configured": True}

    # load_effective_ai_config builds OpenAICompatChatModel with the decrypted key.
    engine = create_engine(with_database(get_app_engine().url.render_as_string(hide_password=False), db.info.dbname))
    try:
        with engine.connect() as conn:
            cfg = load_effective_ai_config(conn)
            assert cfg.llm_provider == "openai" and cfg.llm_model == "gpt-4o" and cfg.llm_api_key == secret
            chat = build_chat_model(cfg)
            assert isinstance(chat, OpenAICompatChatModel) and chat.info() == {"provider": "openai", "model": "gpt-4o"}
    finally:
        engine.dispose()

    # Deleting key of the active provider without .env fallback returns 409.
    del_active = client.delete("/api/v1/settings/llm/providers/openai/key", headers=mgr)
    assert del_active.status_code == 409
    assert del_active.json()["error"]["code"] == "INVALID_TRANSITION"

    # Switch to Anthropic with its own key; OpenAI's saved key remains intact, then can be deleted.
    claude_secret = "sk-ant-api03-claude-demo-9999"
    r3 = client.put(
        "/api/v1/settings/llm",
        headers=adm,
        json={"provider": "anthropic", "model": "claude-sonnet-4-5", "api_key": claude_secret},
    )
    assert r3.status_code == 200 and claude_secret not in r3.text
    assert next(p for p in r3.json()["providers"] if p["id"] == "openai")["has_api_key"] is True

    engine2 = create_engine(with_database(get_app_engine().url.render_as_string(hide_password=False), db.info.dbname))
    try:
        with engine2.connect() as conn:
            cfg2 = load_effective_ai_config(conn)
            assert isinstance(build_chat_model(cfg2), AnthropicChatModel)
    finally:
        engine2.dispose()

    del_inactive = client.delete("/api/v1/settings/llm/providers/openai/key", headers=mgr)
    assert del_inactive.status_code == 200
    assert next(p for p in del_inactive.json()["providers"] if p["id"] == "openai")["has_api_key"] is False

    # Reset restores .env defaults.
    rst = client.post("/api/v1/settings/llm/reset", headers=mgr)
    assert rst.status_code == 200
    assert rst.json()["active"]["source"] == "env"

    # Audit log captures changes without leaking any secrets.
    events = db.execute("SELECT action, status, details FROM audit.events WHERE event_type = 'ai.model_settings' ORDER BY id").fetchall()
    assert [e["action"] for e in events] == ["update", "update", "update", "delete_api_key", "reset"]
    blob = json.dumps([dict(e) for e in events], default=str)
    assert secret not in blob and claude_secret not in blob and "3456" not in blob and "9999" not in blob


def test_saving_cloud_provider_without_api_key_returns_422(client, auth):
    r = client.put(
        "/api/v1/settings/llm",
        headers=auth("manager"),
        json={"provider": "deepseek", "model": "deepseek-chat"},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_discover_and_test_connection_service_with_mock_transports(db):
    from sqlalchemy.orm import sessionmaker

    row = db.execute("SELECT id, username, display_name, role FROM app.users WHERE username = 'manager'").fetchone()
    mgr = CurrentUser(id=row["id"], username=row["username"], display_name=row["display_name"], role=row["role"])
    engine = create_engine(with_database(get_app_engine().url.render_as_string(hide_password=False), db.info.dbname))
    SessionLocal = sessionmaker(bind=engine)
    try:
        with SessionLocal.begin() as session:
            # Ollama filters out embedding-only models.
            ollama_transport = httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={
                        "models": [
                            {
                                "name": "qwen2.5:3b",
                                "size": 1929912432,
                                "capabilities": ["completion", "tools"],
                                "details": {"family": "qwen2", "parameter_size": "3.1B"},
                            },
                            {
                                "name": "bge-m3:latest",
                                "size": 1157672605,
                                "capabilities": ["embedding"],
                                "details": {"family": "bert", "parameter_size": "566M"},
                            },
                        ]
                    },
                )
            )
            disc_ollama = discover_provider_models(session, provider="ollama", transport=ollama_transport)
            assert disc_ollama["reachable"] is True
            assert [m["id"] for m in disc_ollama["models"]] == ["qwen2.5:3b"]

            res_ok = check_provider_connection(session, mgr, provider="ollama", model="qwen2.5:3b", transport=ollama_transport)
            assert res_ok["ok"] is True and res_ok["status"] == "connected"

            res_missing = check_provider_connection(session, mgr, provider="ollama", model="llama3:8b", transport=ollama_transport)
            assert res_missing["ok"] is False and res_missing["status"] == "model_not_found"

            # OpenAI discovery filters non-chat models.
            openai_transport = httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={"data": [{"id": "gpt-4o-mini"}, {"id": "whisper-1"}, {"id": "text-embedding-3-large"}, {"id": "gpt-4o"}]},
                )
            )
            disc_openai = discover_provider_models(session, provider="openai", api_key="sk-test-1234567890abcdef", transport=openai_transport)
            assert disc_openai["reachable"] is True
            assert [m["id"] for m in disc_openai["models"]] == ["gpt-4o", "gpt-4o-mini"]

            # 404 /models falls back to 1-token chat ping.
            def fallback_handler(req: httpx.Request) -> httpx.Response:
                if req.url.path.endswith("/models"):
                    return httpx.Response(404)
                return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

            res_fb = check_provider_connection(
                session,
                mgr,
                provider="openai_compat",
                model="custom-model",
                base_url="https://openrouter.ai/api/v1",
                api_key="sk-or-test-1234567890",
                transport=httpx.MockTransport(fallback_handler),
            )
            assert res_fb["ok"] is True and res_fb["status"] == "connected"

            # Anthropic auth failure.
            auth_fail = httpx.MockTransport(lambda req: httpx.Response(401, json={"error": {"message": "bad key"}}))
            res_auth = check_provider_connection(
                session,
                mgr,
                provider="anthropic",
                model="claude-sonnet-4-5",
                api_key="sk-ant-bad-key-12345",
                transport=auth_fail,
            )
            assert res_auth["ok"] is False and res_auth["status"] == "auth_error"
    finally:
        engine.dispose()
