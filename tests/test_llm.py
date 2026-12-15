"""Tests for lorekeeper/llm.py: provider settings and the llm(messages) wrapper. No network calls."""
from types import SimpleNamespace

import pytest

from lorekeeper.llm import DEFAULT_MODELS, make_client, make_llm, settings_from_env


def test_ollama_needs_no_key_and_uses_local_address():
    client, model = make_client("ollama")
    assert "localhost:11434" in str(client.base_url)
    assert model == DEFAULT_MODELS["ollama"]


def test_groq_without_key_is_refused():
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        make_client("groq", api_key=None)


def test_groq_with_key_and_model_override():
    client, model = make_client("GROQ", api_key="test-key", model="some-model")
    assert "api.groq.com" in str(client.base_url)
    assert model == "some-model"


def test_unknown_provider_is_refused():
    with pytest.raises(ValueError, match="Unknown PROVIDER"):
        make_client("openai")


def test_command_line_provider_wins(monkeypatch):
    monkeypatch.setenv("PROVIDER", "ollama")
    assert settings_from_env(["app.py", "--provider", "groq"])["provider"] == "groq"
    assert settings_from_env(["app.py"])["provider"] == "ollama"


def test_max_tokens_default_and_override(monkeypatch):
    monkeypatch.delenv("MAX_TOKENS", raising=False)
    assert settings_from_env()["max_tokens"] == 900
    monkeypatch.setenv("MAX_TOKENS", "500")
    assert settings_from_env()["max_tokens"] == 500


class FakeClient:
    """Stands in for the OpenAI client and remembers what it was asked."""
    def __init__(self, reply):
        self.reply, self.calls = reply, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))])


def test_make_llm_returns_reply_text_and_passes_settings():
    fake = FakeClient("hello")
    llm = make_llm(fake, "m1", max_tokens=123)
    assert llm([{"role": "user", "content": "hi"}]) == "hello"
    assert fake.calls[0]["model"] == "m1" and fake.calls[0]["max_tokens"] == 123


def test_make_llm_empty_reply_becomes_empty_string():
    assert make_llm(FakeClient(None), "m")([]) == ""
