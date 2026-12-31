import os
import json

from langchain_openai import ChatOpenAI


def create_llm():
    """Create an LLM client based on the configured provider."""

    provider = os.getenv(
        "LLM_PROVIDER", "openai"
    ).strip().lower()

    # Groq
    if provider == "groq":
        from .groq_failover import GroqPool

        primary = os.getenv("GROQ_API_KEY", "").strip()
        if not primary:
            raise ValueError("GROQ_API_KEY is required.")
        extras = os.getenv("GROQ_FALLBACK_KEYS", "").split(",")
        keys = tuple(dict.fromkeys([primary] + [k.strip() for k in extras if k.strip()]))
        model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

        def make_client(key):
            return ChatOpenAI(model=model, base_url="https://api.groq.com/openai/v1",
                              api_key=key, temperature=0, max_retries=0)

        return make_client(primary) if len(keys) == 1 else GroqPool(keys, make_client)

    # Grok / xAI
    elif provider in {"grok", "xai"}:
        api_key = os.getenv("XAI_API_KEY")
        model = os.getenv("LLM_MODEL")

        if not api_key:
            raise ValueError("XAI_API_KEY is required.")

        if not model:
            raise ValueError("LLM_MODEL is required for Grok.")

        return ChatOpenAI(
            model=model,
            base_url="https://api.x.ai/v1",
            api_key=api_key,
        )

    # OpenAI and custom compatible endpoints
    elif provider == "openai":
        raw_headers = os.getenv(
            "LLM_DEFAULT_HEADERS", "{}"
        )

        return ChatOpenAI(
            model=os.getenv("LLM_MODEL", "gpt-5.1"),
            base_url=os.getenv("LLM_BASE_URL"),
            api_key=os.getenv("OPENAI_API_KEY", "EMPTY"),
            default_headers=json.loads(raw_headers),
            temperature=0,
        )

    else:
        raise ValueError(
            f"Unsupported LLM provider: {provider}"
        )