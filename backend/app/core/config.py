"""Application settings read from environment (and the repo-root `.env` if present)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

APP_VERSION = "0.1.0"
# Used only when APP_ENV=development and APP_SECRET_KEY is unset/placeholder.
_DEV_FALLBACK_SECRET = "scic-development-only-secret-not-for-production"
_PLACEHOLDER_SECRETS = {"", "replace-with-a-random-local-secret", "change-me"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime role (scic_app).
    database_url: str = "postgresql+psycopg://scic_app:change-me@127.0.0.1:5432/scic_demo"
    # AI Text-to-SQL role (scic_reader).
    database_readonly_url: str = "postgresql+psycopg://scic_reader:change-me@127.0.0.1:5432/scic_demo"
    # Owner role (scic_admin): migrations and seeding only.
    database_admin_url: str = "postgresql+psycopg://scic_admin:change-me@127.0.0.1:5432/scic_demo"

    # Application
    app_env: str = "development"
    app_name: str = "Supply Chain Intelligence Copilot"
    app_secret_key: str = ""
    access_token_ttl_minutes: int = 480
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"

    # Safety limits (shared with the AI module)
    sql_max_rows: int = 200
    sql_statement_timeout_ms: int = 5000
    copilot_max_tool_calls: int = 6
    copilot_max_steps: int = 10

    # LLM / embeddings (status display only in M3; never exposes secrets)
    llm_provider: str = "ollama"
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_model: str = "CHANGE_ME_AFTER_MODEL_SELECTION"
    llm_temperature: float = 0.1
    llm_timeout_seconds: int = 45
    embedding_provider: str = "local"
    embedding_model: str = "CHANGE_ME_AFTER_MODEL_SELECTION"

    @property
    def is_development(self) -> bool:
        return self.app_env.strip().lower() == "development"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def secret_key(self) -> str:
        """Token signing key. Outside development a real key is mandatory."""
        key = self.app_secret_key.strip()
        if key in _PLACEHOLDER_SECRETS:
            if self.is_development:
                return _DEV_FALLBACK_SECRET
            raise RuntimeError("APP_SECRET_KEY must be set to a random value outside development")
        return key


@lru_cache
def get_settings() -> Settings:
    return Settings()
