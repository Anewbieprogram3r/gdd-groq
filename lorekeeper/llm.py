"""
The model client, shared by the app (app.py) and the MCP server (mcp_server.py).

Ollama (local) and Groq (cloud) both speak the OpenAI API format, so one `openai` client
talks to either; only the address, key and default model differ.
"""
import os

from openai import OpenAI

ENDPOINTS = {"ollama": "http://localhost:11434/v1", "groq": "https://api.groq.com/openai/v1"}
DEFAULT_MODELS = {"ollama": "qwen2.5:3b", "groq": "qwen/qwen3.8-27b"}


def settings_from_env(argv=()) -> dict:
    """Read PROVIDER, GROQ_API_KEY, MODEL and MAX_TOKENS from the environment (.env);
    `--provider groq|ollama` in argv wins over PROVIDER."""
    provider = os.environ.get("PROVIDER", "ollama").lower()
    argv = list(argv)
    if "--provider" in argv and argv.index("--provider") + 1 < len(argv):
        provider = argv[argv.index("--provider") + 1].lower()
    return {
        "provider": provider,
        "api_key": os.environ.get("GROQ_API_KEY"),
        "model": os.environ.get("MODEL"),
        "max_tokens": int(os.environ.get("MAX_TOKENS", 900)),  # Groq free tier: 1000 output tokens/min
    }


def make_client(provider: str, api_key: str | None = None, model: str | None = None):
    """Return (client, model name) for "ollama" or "groq". Raises ValueError for a bad setting."""
    provider = (provider or "").lower()
    if provider not in ENDPOINTS:
        raise ValueError(f"Unknown PROVIDER '{provider}'. Use 'ollama' or 'groq'.")
    if provider == "groq" and not api_key:
        raise ValueError("GROQ_API_KEY not found. Add it to .env or use PROVIDER=ollama.")
    key = api_key if provider == "groq" else "ollama"   # Ollama ignores the key but the client needs one
    return OpenAI(base_url=ENDPOINTS[provider], api_key=key), model or DEFAULT_MODELS[provider]


def make_llm(client, model: str, max_tokens: int = 900, temperature: float = 0.2):
    """Wrap the client as llm(messages) -> str, the shape every lorekeeper function expects."""
    def llm(messages):
        """Send the messages to the model and return its reply text ("" if empty)."""
        response = client.chat.completions.create(model=model, messages=messages,
                                                  temperature=temperature, max_tokens=max_tokens)
        return response.choices[0].message.content or ""
    return llm
