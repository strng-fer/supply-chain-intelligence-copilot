"""Model provider factory.

``get_chat_model()`` always returns a ChatModel; when nothing usable is configured
it returns ``DisabledChatModel`` whose calls raise ``ModelUnavailable``.
``get_embedding_model()`` returns None when embeddings are not configured
(knowledge indexing then stores NULL embeddings and retrieval is lexical).

Tests swap implementations with ``use_providers(chat=..., embedding=...)``. The
override is process-global on purpose: the Copilot graph runs in a worker thread.
"""
from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from app.ai.providers.anthropic import AnthropicChatModel
from app.ai.providers.base import EMBEDDING_DIM, ChatMessage, ChatModel, EmbeddingModel, ModelUnavailable
from app.ai.providers.ollama import OllamaChatModel, OllamaEmbeddingModel
from app.ai.providers.openai_compat import OpenAICompatChatModel
from app.ai.settings import AIConfig, ai_config

_UNSET = object()
_lock = threading.Lock()
_override: dict[str, object] = {}


class DisabledChatModel:
    def __init__(self, provider: str, model: str, reason: str) -> None:
        self.provider, self.model, self.reason = provider, model, reason

    def info(self) -> dict[str, str]:
        return {"provider": self.provider, "model": self.model}

    def health(self) -> bool:
        return False

    def complete(self, messages: list[ChatMessage], *, json_mode: bool = True,
                 timeout_s: float | None = None) -> str:
        raise ModelUnavailable(self.reason, provider=self.provider, model=self.model, reason="not_configured")


def build_chat_model(cfg: AIConfig) -> ChatModel:
    if not cfg.llm_configured:
        return DisabledChatModel(cfg.llm_provider, cfg.llm_model, "LLM_MODEL is not configured")
    if cfg.llm_provider == "ollama":
        return OllamaChatModel(cfg.llm_base_url, cfg.llm_model, temperature=cfg.llm_temperature,
                               timeout_s=cfg.llm_timeout_s, num_ctx=cfg.llm_num_ctx,
                               num_predict=cfg.llm_num_predict, max_retries=cfg.llm_max_retries,
                               keep_alive=cfg.llm_keep_alive)
    if cfg.llm_provider in ("openai", "deepseek", "openai_compat"):
        if not cfg.llm_api_key:
            return DisabledChatModel(cfg.llm_provider, cfg.llm_model, f"{cfg.llm_provider} requires LLM_API_KEY")
        return OpenAICompatChatModel(cfg.llm_base_url, cfg.llm_model, cfg.llm_api_key,
                                     provider_name=cfg.llm_provider,
                                     temperature=cfg.llm_temperature, timeout_s=cfg.llm_timeout_s,
                                     max_tokens=max(cfg.llm_num_predict, 1800), max_retries=cfg.llm_max_retries)
    if cfg.llm_provider == "anthropic":
        if not cfg.llm_api_key:
            return DisabledChatModel(cfg.llm_provider, cfg.llm_model, "anthropic requires LLM_API_KEY")
        return AnthropicChatModel(cfg.llm_base_url, cfg.llm_model, cfg.llm_api_key,
                                  temperature=cfg.llm_temperature, timeout_s=cfg.llm_timeout_s,
                                  max_tokens=max(cfg.llm_num_predict, 1800), max_retries=cfg.llm_max_retries)
    return DisabledChatModel(cfg.llm_provider, cfg.llm_model, f"unsupported LLM_PROVIDER {cfg.llm_provider!r}")


def build_embedding_model(cfg: AIConfig) -> EmbeddingModel | None:
    if not cfg.embedding_configured or cfg.embedding_provider in ("none", "disabled", ""):
        return None
    if cfg.embedding_provider in ("ollama", "local"):
        return OllamaEmbeddingModel(cfg.embedding_base_url, cfg.embedding_model, dim=cfg.embedding_dim,
                                    timeout_s=cfg.embedding_timeout_s, max_retries=cfg.llm_max_retries)
    return None


def get_chat_model(cfg: AIConfig | None = None) -> ChatModel:
    with _lock:
        chat = _override.get("chat", _UNSET)
    if chat is not _UNSET:
        return chat  # type: ignore[return-value]
    return build_chat_model(cfg or ai_config())


def get_embedding_model(cfg: AIConfig | None = None) -> EmbeddingModel | None:
    with _lock:
        emb = _override.get("embedding", _UNSET)
    if emb is not _UNSET:
        return emb  # type: ignore[return-value]
    return build_embedding_model(cfg or ai_config())


@contextmanager
def use_providers(*, chat: object = _UNSET, embedding: object = _UNSET) -> Iterator[None]:
    with _lock:
        saved = dict(_override)
        if chat is not _UNSET:
            _override["chat"] = chat
        if embedding is not _UNSET:
            _override["embedding"] = embedding
    try:
        yield
    finally:
        with _lock:
            _override.clear()
            _override.update(saved)


__all__ = [
    "EMBEDDING_DIM", "AnthropicChatModel", "ChatMessage", "ChatModel", "EmbeddingModel",
    "ModelUnavailable", "DisabledChatModel", "build_chat_model", "build_embedding_model",
    "get_chat_model", "get_embedding_model", "use_providers",
]
