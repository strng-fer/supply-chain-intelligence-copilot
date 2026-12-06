"""Application settings read from environment (and the repo-root `.env` if present)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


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


@lru_cache
def get_settings() -> Settings:
    return Settings()
