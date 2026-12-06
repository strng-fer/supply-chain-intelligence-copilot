"""Model provider adapters and fakes (no network: httpx.MockTransport)."""
from __future__ import annotations

import json
import math

import httpx
import pytest

from app.ai.providers import (
    DisabledChatModel,
    build_chat_model,
    build_embedding_model,
    get_chat_model,
    get_embedding_model,
    use_providers,
)
from app.ai.providers.base import ChatModel, EmbeddingModel, ModelUnavailable
from app.ai.providers.fake import FailingChatModel, FakeChatModel, FakeEmbeddingModel
from app.ai.providers.ollama import OllamaChatModel, OllamaEmbeddingModel
from app.ai.providers.openai_compat import OpenAICompatChatModel
from app.ai.settings import ai_config

MSGS = [{"role": "system", "content": "TASK: classify"}, {"role": "user", "content": "halo"}]


def chat(handler, **kw) -> OllamaChatModel:
    return OllamaChatModel("http://ollama.test", "qwen-test", transport=httpx.MockTransport(handler),
                           backoff_s=0, **kw)


def test_ollama_chat_success_payload():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(json.loads(req.content))
        assert req.url.path == "/api/chat"
        return httpx.Response(200, json={"message": {"role": "assistant", "content": '{"ok": true}'}})

    m = chat(handler, num_ctx=32768, temperature=0.2)
    assert m.complete(MSGS) == '{"ok": true}'
    body = seen[0]
    assert body["format"] == "json" and body["stream"] is False and body["model"] == "qwen-test"
    assert body["options"]["num_ctx"] == 4096 and body["options"]["temperature"] == 0.2
    assert body["messages"] == MSGS
    m.complete(MSGS, json_mode=False)
    assert "format" not in seen[1]
    assert m.info() == {"provider": "ollama", "model": "qwen-test"}


def test_ollama_retry_then_success():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503)
        if calls["n"] == 2:
            raise httpx.ConnectError("refused", request=req)
        return httpx.Response(200, json={"message": {"content": "{}"}})

    assert chat(handler).complete(MSGS) == "{}"
    assert calls["n"] == 3  # 1 attempt + 2 retries


def test_ollama_failure_raises_model_unavailable_after_two_retries():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(500)

    with pytest.raises(ModelUnavailable) as info:
        chat(handler, max_retries=5).complete(MSGS)
    assert calls["n"] == 3 and info.value.provider == "ollama"


@pytest.mark.parametrize("response", [httpx.Response(404, json={"error": "model not found"}),
                                      httpx.Response(200, text="not json"),
                                      httpx.Response(200, json={"message": {}})])
def test_ollama_bad_responses_not_retried(response):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return response

    with pytest.raises(ModelUnavailable):
        chat(handler).complete(MSGS)
    assert calls["n"] == 1


def test_ollama_read_timeout_is_model_unavailable_without_retry():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        raise httpx.ReadTimeout("slow", request=req)

    with pytest.raises(ModelUnavailable) as info:
        chat(handler).complete(MSGS, timeout_s=2)
    assert info.value.reason == "timeout" and calls["n"] == 1


def test_ollama_embeddings_batches_and_validates_dim():
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        assert req.url.path == "/api/embed"
        return httpx.Response(200, json={"embeddings": [[0.1] * 1024 for _ in body["input"]]})

    m = OllamaEmbeddingModel("http://ollama.test", "bge-m3", transport=httpx.MockTransport(handler), batch_size=2,
                             backoff_s=0)
    out = m.embed(["a", "b", "c"])
    assert len(out) == 3 and all(len(v) == 1024 for v in out)
    assert [b["input"] for b in seen] == [["a", "b"], ["c"]] and seen[0]["model"] == "bge-m3"

    bad = OllamaEmbeddingModel("http://ollama.test", "x", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"embeddings": [[0.1] * 3]})), backoff_s=0)
    with pytest.raises(ModelUnavailable):
        bad.embed(["a"])


def test_ollama_health_uses_tags():
    ok = chat(lambda r: httpx.Response(200, json={"models": [{"name": "qwen-test:latest"}]}))
    assert ok.health()
    assert not chat(lambda r: httpx.Response(200, json={"models": [{"name": "other"}]})).health()
    assert not chat(lambda r: httpx.Response(500)).health()


def test_openai_compat_disabled_without_key():
    cfg = ai_config()
    cfg = type(cfg)(**{**cfg.__dict__, "llm_provider": "openai_compat", "llm_model": "gpt-x", "llm_api_key": ""})
    m = build_chat_model(cfg)
    assert isinstance(m, DisabledChatModel) and not m.health()
    with pytest.raises(ModelUnavailable) as info:
        m.complete(MSGS)
    assert info.value.reason == "not_configured"
    with pytest.raises(ValueError):
        OpenAICompatChatModel("http://x", "m", "")


def test_openai_compat_with_key_sends_bearer_and_hides_key():
    secret = "sk-test-SECRET-123"
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"a": 1}'}}]})

    cfg = ai_config()
    cfg = type(cfg)(**{**cfg.__dict__, "llm_provider": "openai_compat", "llm_model": "gpt-x",
                       "llm_api_key": secret, "llm_base_url": "http://compat.test"})
    m = build_chat_model(cfg)
    assert isinstance(m, OpenAICompatChatModel)
    m._transport = httpx.MockTransport(handler)
    assert m.complete(MSGS) == '{"a": 1}'
    assert seen[0].url.path == "/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {secret}"
    assert json.loads(seen[0].content)["response_format"] == {"type": "json_object"}
    assert secret not in repr(m) and secret not in json.dumps(m.info())


def test_unconfigured_models_are_disabled():
    cfg = ai_config()
    cfg = type(cfg)(**{**cfg.__dict__, "llm_model": "CHANGE_ME_AFTER_MODEL_SELECTION",
                       "embedding_model": "CHANGE_ME_AFTER_MODEL_SELECTION"})
    assert isinstance(build_chat_model(cfg), DisabledChatModel)
    assert build_embedding_model(cfg) is None
    cfg2 = type(cfg)(**{**cfg.__dict__, "llm_provider": "ollama", "llm_model": "qwen2.5:3b",
                        "embedding_provider": "local", "embedding_model": "bge-m3"})
    assert isinstance(build_chat_model(cfg2), OllamaChatModel)
    assert isinstance(build_embedding_model(cfg2), OllamaEmbeddingModel)
    assert ai_config().llm_num_ctx <= 4096


def test_factories_overridable():
    fake_chat, fake_emb = FakeChatModel("{}"), FakeEmbeddingModel()
    with use_providers(chat=fake_chat, embedding=fake_emb):
        assert get_chat_model() is fake_chat and get_embedding_model() is fake_emb
        with use_providers(embedding=None):
            assert get_embedding_model() is None and get_chat_model() is fake_chat
        assert get_embedding_model() is fake_emb
    assert get_chat_model() is not fake_chat


def test_fakes_satisfy_protocols():
    assert isinstance(FakeChatModel(), ChatModel) and isinstance(FailingChatModel(), ChatModel)
    assert isinstance(OllamaChatModel("http://x", "m"), ChatModel)
    assert isinstance(FakeEmbeddingModel(), EmbeddingModel) and FakeEmbeddingModel().dim == 1024


def test_fake_chat_model_modes():
    assert FakeChatModel('{"x": 1}').complete(MSGS) == '{"x": 1}'
    seq = FakeChatModel(["a", "b"])
    assert [seq.complete(MSGS) for _ in range(3)] == ["a", "b", "b"]
    fn = FakeChatModel(lambda msgs: msgs[-1]["content"].upper())
    assert fn.complete(MSGS) == "HALO"
    mapped = FakeChatModel({"classify": '{"intent": "kpi_lookup"}'})
    assert mapped.complete(MSGS) == '{"intent": "kpi_lookup"}'
    assert mapped.calls[0]["task"] == "classify" and mapped.calls[0]["json_mode"] is True
    with pytest.raises(ModelUnavailable):
        FailingChatModel().complete(MSGS)


def _cos(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_fake_embedder_deterministic_normalized_and_similarity_ordered():
    e1, e2 = FakeEmbeddingModel(), FakeEmbeddingModel()
    texts = ["stock cover and risk for inventory", "stock cover risk", "carrier delay escalation"]
    v1, v2 = e1.embed(texts), e2.embed(texts)
    assert v1 == v2 and all(len(v) == 1024 for v in v1)
    assert all(math.isclose(math.sqrt(sum(x * x for x in v)), 1.0, rel_tol=1e-9) for v in v1)
    assert _cos(v1[0], v1[1]) > _cos(v1[0], v1[2])
    assert _cos(v1[0], v1[2]) == 0.0
    assert len(e1.embed([""])[0]) == 1024
