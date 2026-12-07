"""Schemas for Manager/Admin LLM model configuration and active model inspection."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProviderId = Literal["ollama", "openai", "anthropic", "deepseek", "openai_compat"]
ApiKeySource = Literal["none", "saved", "env"]


class ActiveLlmConfig(BaseModel):
    provider: ProviderId
    provider_label: str
    model: str
    base_url: str
    base_url_host: str | None = None
    temperature: float
    configured: bool
    source: Literal["database", "env"]
    updated_at: datetime | None = None
    updated_by: str | None = None


class EnvDefaultLlmConfig(BaseModel):
    provider: str
    model: str
    base_url: str
    temperature: float
    configured: bool


class ProviderOption(BaseModel):
    id: ProviderId
    label: str
    protocol: Literal["ollama", "openai_compat", "anthropic"]
    default_base_url: str
    saved_base_url: str | None = None
    requires_api_key: bool
    has_api_key: bool
    api_key_source: ApiKeySource
    api_key_hint: str | None = None
    suggested_models: list[str]


class EmbeddingConfigInfo(BaseModel):
    provider: str
    model: str
    configured: bool
    dimension: int


class LlmSettingsResponse(BaseModel):
    active: ActiveLlmConfig
    env_defaults: EnvDefaultLlmConfig
    providers: list[ProviderOption]
    embedding: EmbeddingConfigInfo


class LlmSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderId
    model: str = Field(min_length=1, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    api_key: str | None = Field(default=None, max_length=500)
    clear_api_key: bool = False


class LlmDiscoverModelsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderId
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)


class DiscoveredModel(BaseModel):
    id: str
    label: str
    parameter_size: str | None = None
    family: str | None = None
    size_bytes: int | None = None
    source: Literal["live", "suggested"] = "live"


class LlmDiscoverModelsResponse(BaseModel):
    provider: ProviderId
    reachable: bool
    models: list[DiscoveredModel]
    suggested_models: list[str]
    error: str | None = None


class LlmTestConnectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderId
    model: str = Field(min_length=1, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)


class LlmTestConnectionResponse(BaseModel):
    ok: bool
    status: str
    message: str
    latency_ms: int | None = None


class ActiveModelResponse(BaseModel):
    provider: str
    model: str
    configured: bool
