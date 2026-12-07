"""Runtime LLM model configuration endpoints (MANAGER+). Never returns API keys."""
from __future__ import annotations

from fastapi import APIRouter

from app.ai.model_settings import (
    delete_provider_api_key,
    discover_provider_models,
    get_llm_settings_view,
    reset_llm_settings,
    save_llm_settings,
    test_provider_connection,
)
from app.api.deps import DbSession, ManagerUser
from app.schemas.common import ERROR_RESPONSES
from app.schemas.llm_settings import (
    LlmDiscoverModelsRequest,
    LlmDiscoverModelsResponse,
    LlmSettingsResponse,
    LlmSettingsUpdateRequest,
    LlmTestConnectionRequest,
    LlmTestConnectionResponse,
    ProviderId,
)

router = APIRouter(
    prefix="/settings/llm",
    tags=["settings"],
    responses={**ERROR_RESPONSES, 409: ERROR_RESPONSES[422] | {"description": "INVALID_TRANSITION"}},
)


@router.get("", response_model=LlmSettingsResponse, summary="Get active LLM model configuration (MANAGER+)")
def read_llm_settings(session: DbSession, _user: ManagerUser) -> dict:
    return get_llm_settings_view(session)


@router.put("", response_model=LlmSettingsResponse, summary="Update active LLM provider/model and API key (MANAGER+)")
def update_llm_settings(body: LlmSettingsUpdateRequest, session: DbSession, user: ManagerUser) -> dict:
    return save_llm_settings(
        session,
        user,
        provider=body.provider,
        model=body.model,
        base_url=body.base_url,
        temperature=body.temperature,
        api_key=body.api_key,
        clear_api_key=body.clear_api_key,
    )


@router.post("/reset", response_model=LlmSettingsResponse, summary="Reset active LLM model to .env defaults (MANAGER+)")
def reset_to_env_defaults(session: DbSession, user: ManagerUser) -> dict:
    return reset_llm_settings(session, user)


@router.delete(
    "/providers/{provider}/key",
    response_model=LlmSettingsResponse,
    summary="Delete stored API key for a provider (MANAGER+)",
)
def remove_provider_key(provider: ProviderId, session: DbSession, user: ManagerUser) -> dict:
    return delete_provider_api_key(session, user, provider)


@router.post("/models", response_model=LlmDiscoverModelsResponse, summary="Discover available chat models (MANAGER+)")
def list_provider_models(body: LlmDiscoverModelsRequest, session: DbSession, _user: ManagerUser) -> dict:
    return discover_provider_models(session, provider=body.provider, base_url=body.base_url, api_key=body.api_key)


@router.post("/test", response_model=LlmTestConnectionResponse, summary="Test LLM provider connection (MANAGER+)")
def test_connection(body: LlmTestConnectionRequest, session: DbSession, user: ManagerUser) -> dict:
    return test_provider_connection(
        session,
        user,
        provider=body.provider,
        model=body.model,
        base_url=body.base_url,
        api_key=body.api_key,
    )


__all__ = ["router"]
