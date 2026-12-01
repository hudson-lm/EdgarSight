"""What every LLM provider must offer, so the rest of the code doesn't care which one is used."""
from __future__ import annotations

from typing import Protocol


class LLMError(RuntimeError):
    """The LLM could not be reached or returned something unusable."""


class LLMClient(Protocol):
    """Any object with this method counts as an LLM client (Ollama now, Gemini later)."""

    name: str

    def complete(self, system: str, user: str) -> str:
        """Send instructions (system) and the request (user); return the model's reply."""
        ...