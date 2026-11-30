"""Choose the LLM provider from .env, so switching is a one-line change."""
from __future__ import annotations

import os

import finrag.config  # noqa: F401  (importing it loads the .env file)
from finrag.llm.base import LLMClient
from finrag.llm.ollama import OllamaClient

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen3.5:4b"


def get_llm() -> LLMClient:
    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()

    if provider == "ollama":
        host = os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
        model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        return OllamaClient(host=host, model=model)

    if provider == "gemini":
        raise NotImplementedError("Gemini support comes later. Use LLM_PROVIDER=ollama for now.")

    raise ValueError(f"Unknown LLM_PROVIDER {provider!r}. Use 'ollama'.")