"""AI-module settings.

Shared limits and model names come from ``app.core.config.Settings`` (owned by
the backend). Extra AI-only knobs are read here from the same environment /
``.env`` files so the core settings class does not need to change.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BACKEND_DIR, REPO_ROOT, Settings, get_settings

PLACEHOLDER_PREFIX = "CHANGE_ME"


class AIExtraSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Only used when LLM_PROVIDER=openai_compat. Never logged or returned.
    llm_api_key: SecretStr = SecretStr("")
    llm_num_ctx: int = 4096
    llm_num_predict: int = 700
    llm_max_retries: int = 2
    embedding_base_url: str = ""
    embedding_timeout_seconds: int = 60
    copilot_deadline_seconds: float = 60.0
    # Prompt budget for the synthesis call. CPU-only machines read ~25 tokens/s, so a small prompt matters.
    copilot_prompt_rows: int = 10
    copilot_prompt_docs: int = 5
    copilot_prompt_doc_chars: int = 2000
    # How long Ollama keeps the model loaded between questions (avoids a reload per question).
    llm_keep_alive: str = "30m"
    rag_top_k: int = 5
    # Cosine similarity floor for vector hits (bge-m3 unrelated text is ~0.3-0.4).
    rag_min_vector_score: float = 0.45


@lru_cache
def get_ai_extra() -> AIExtraSettings:
    return AIExtraSettings()


@dataclass(frozen=True)
class AIConfig:
    llm_provider: str
    llm_base_url: str
    llm_model: str
    llm_temperature: float
    llm_timeout_s: float
    llm_num_ctx: int
    llm_num_predict: int
    llm_max_retries: int
    llm_api_key: str
    embedding_provider: str
    embedding_base_url: str
    embedding_model: str
    embedding_dim: int
    embedding_timeout_s: float
    sql_max_rows: int
    sql_statement_timeout_ms: int
    max_tool_calls: int
    max_steps: int
    deadline_s: float
    rag_top_k: int
    rag_min_vector_score: float
    prompt_rows: int = 10
    prompt_docs: int = 5
    prompt_doc_chars: int = 2000
    llm_keep_alive: str = "30m"
    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_model) and not self.llm_model.startswith(PLACEHOLDER_PREFIX)

    @property
    def embedding_configured(self) -> bool:
        return bool(self.embedding_model) and not self.embedding_model.startswith(PLACEHOLDER_PREFIX)


def ai_config(settings: Settings | None = None, extra: AIExtraSettings | None = None) -> AIConfig:
    """Read on every call (cheap) so tests can patch ``get_settings()`` attributes."""
    s = settings or get_settings()
    x = extra or get_ai_extra()
    return AIConfig(
        llm_provider=(s.llm_provider or "ollama").strip().lower(),
        llm_base_url=s.llm_base_url.rstrip("/"),
        llm_model=s.llm_model,
        llm_temperature=float(s.llm_temperature),
        llm_timeout_s=float(s.llm_timeout_seconds),
        llm_num_ctx=max(512, min(int(x.llm_num_ctx), 4096)),
        llm_num_predict=int(x.llm_num_predict),
        llm_max_retries=max(0, min(int(x.llm_max_retries), 2)),
        llm_api_key=x.llm_api_key.get_secret_value(),
        embedding_provider=(s.embedding_provider or "ollama").strip().lower(),
        embedding_base_url=(x.embedding_base_url or s.llm_base_url).rstrip("/"),
        embedding_model=s.embedding_model,
        embedding_dim=1024,  # knowledge.chunks.embedding is vector(1024); not configurable
        embedding_timeout_s=float(x.embedding_timeout_seconds),
        sql_max_rows=int(s.sql_max_rows),
        sql_statement_timeout_ms=int(s.sql_statement_timeout_ms),
        max_tool_calls=int(s.copilot_max_tool_calls),
        max_steps=int(s.copilot_max_steps),
        deadline_s=float(x.copilot_deadline_seconds),
        rag_top_k=int(x.rag_top_k),
        rag_min_vector_score=float(x.rag_min_vector_score),
        prompt_rows=max(1, min(int(x.copilot_prompt_rows), 10)),
        prompt_docs=max(1, min(int(x.copilot_prompt_docs), 5)),
        prompt_doc_chars=max(200, min(int(x.copilot_prompt_doc_chars), 4000)),
        llm_keep_alive=str(x.llm_keep_alive),
    )
