"""AI provider selection (Claude first, Gemini fallback) and the Gemini backend against a fake SDK client."""
import types as pytypes

import pytest

from app.config import get_settings
from app.services import ai, gemini

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"], "additionalProperties": False}


@pytest.fixture
def env(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(get_settings(), "ai_provider", "auto")
    return monkeypatch


def test_no_keys(env):
    assert ai.provider() is None
    with pytest.raises(ai.AIUnavailable, match="ANTHROPIC_API_KEY.*GEMINI_API_KEY"):
        ai.call_json("s", "p", SCHEMA)


def test_claude_preferred_when_both(env):
    env.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    env.setenv("GEMINI_API_KEY", "g-test")
    assert ai.provider() == "claude"
    env.setenv("ANTHROPIC_API_KEY", "")  # docker compose passes empty strings for unset keys
    assert ai.provider() == "gemini"


def test_gemini_fallback_dispatch(env):
    env.setenv("GEMINI_API_KEY", "g-test")
    seen = {}

    def fake(system, prompt, schema, **kw):
        seen.update(kw)
        return {"a": "x"}, "gemini/test"
    env.setattr(gemini, "call_json", fake)
    assert ai.call_json("s", "p", SCHEMA, max_tokens=123) == ({"a": "x"}, "gemini/test")
    assert seen["max_tokens"] == 123 and seen["unavailable"] is ai.AIUnavailable
    assert ai.max_parallel() == get_settings().gemini_parallel == 1


def test_forced_provider(env):
    env.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    env.setattr(get_settings(), "ai_provider", "gemini")
    assert ai.provider() == "gemini"


# ---- Gemini backend with a fake google-genai client

class FakeAPIError(Exception):
    pass


def _install_fake(env, behaviours):
    from google.genai import errors, types

    calls = []

    def make_resp(text, finish="STOP", block=None):
        return pytypes.SimpleNamespace(
            text=text, model_version="gemini-test-001",
            prompt_feedback=pytypes.SimpleNamespace(block_reason=pytypes.SimpleNamespace(name=block)) if block else None,
            candidates=[pytypes.SimpleNamespace(finish_reason=types.FinishReason[finish])])

    class Models:
        def generate_content(self, model, contents, config):
            calls.append((model, config))
            b = behaviours.pop(0)
            if isinstance(b, int):
                raise errors.ClientError(b, {"error": {"code": b, "message": "API key not valid. Please pass a valid API key." if b == 400 else "The Gemini API free tier is not available for this project." if b == 403 else "quota",
                                                       "status": "X"}})
            return make_resp(*b)

    class Client:
        def __init__(self, api_key):
            assert api_key == "g-test"
            self.models = Models()

    env.setattr("google.genai.Client", Client)
    env.setattr(gemini, "BACKOFF_S", (0, 0, 0, 0))
    env.setattr(gemini, "FAST_BACKOFF_S", (0, 0))
    env.setenv("GEMINI_API_KEY", "g-test")
    return calls


def test_gemini_success_and_schema(env):
    calls = _install_fake(env, [('{"a": "hello"}',)])
    out, model = gemini.call_json("sys", "prompt", SCHEMA, max_tokens=999, what="X", unavailable=ai.AIUnavailable)
    assert out == {"a": "hello"} and model == "gemini/gemini-test-001"
    cfg = calls[0][1]
    assert cfg.response_json_schema == SCHEMA and cfg.response_mime_type == "application/json"
    assert cfg.system_instruction == "sys" and cfg.max_output_tokens == 999
    assert calls[0][0] == get_settings().gemini_model


def test_gemini_retries_rate_limit(env):
    calls = _install_fake(env, [429, 429, ('{"a": "ok"}',)])
    out, _ = gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable)
    assert out == {"a": "ok"} and len(calls) == 3


def test_gemini_fast_model_and_fallback(env):
    s = get_settings()
    env.setattr(s, "gemini_fast_model", "fast-model")
    env.setattr(s, "gemini_model", "main-model")
    # explanations use the fast model first
    calls = _install_fake(env, [('{"a": "quick"}',)])
    out, _ = gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable, fast=True)
    assert out == {"a": "quick"} and [c[0] for c in calls] == ["fast-model"]
    # busy fast model: switch to the main model straight away, no waiting
    calls = _install_fake(env, [429, ('{"a": "main"}',)])
    out, _ = gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable, fast=True)
    assert out == {"a": "main"} and [c[0] for c in calls] == ["fast-model", "main-model"]
    # background jobs (fast=False) never use the fast model
    calls = _install_fake(env, [('{"a": "bg"}',)])
    gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable)
    assert [c[0] for c in calls] == ["main-model"]
    # both busy: only short retries, then a clear message
    calls = _install_fake(env, [429] * 4)
    with pytest.raises(ai.AIUnavailable, match="free Gemini plan is busy"):
        gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable, fast=True)
    assert len(calls) == 4  # fast once, main + 2 short retries


def test_explain_uses_fast_path(env):
    env.setenv("GEMINI_API_KEY", "g-test")
    seen = {}

    def fake(system, prompt, schema, **kw):
        seen.update(kw)
        return {"summary": "s"}, "gemini/x"
    env.setattr(gemini, "call_json", fake)
    ai.explain("task", "material")
    assert seen["fast"] is True


def test_gemini_errors(env):
    _install_fake(env, [400])
    with pytest.raises(ai.AIUnavailable, match="rejected the API key"):
        gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable)
    _install_fake(env, [403])
    with pytest.raises(ai.AIUnavailable, match="refused access: The Gemini API free tier is not available"):
        gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable)
    _install_fake(env, [429] * 5)
    with pytest.raises(ai.AIUnavailable, match="free Gemini plan is busy"):
        gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable)
    _install_fake(env, [('{"a": "cut', "MAX_TOKENS")])
    with pytest.raises(ai.AIUnavailable, match="File x was too long"):
        gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="File x", unavailable=ai.AIUnavailable)
    _install_fake(env, [("", "SAFETY")])
    with pytest.raises(ai.AIUnavailable, match="SAFETY"):
        gemini.call_json("s", "p", SCHEMA, max_tokens=10, what="X", unavailable=ai.AIUnavailable)
