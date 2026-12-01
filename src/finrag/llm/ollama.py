"""Talk to a model running locally in Ollama (https://ollama.com)."""
from __future__ import annotations

import re

import requests

from finrag.llm.base import LLMError

# Some models (e.g. Qwen 3.x) can "think out loud" inside <think>...</think>
# before answering. We only want the answer.
THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaClient:
    def __init__(self, host: str, model: str, timeout: float = 300.0):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout          # local models on a CPU can take a while
        self.name = f"ollama/{model}"

    def _payload(self, system: str, user: str, think: bool | None) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {
                "temperature": 0,       # same question -> same answer; no creativity needed
                "num_ctx": 8192,        # room for the instructions plus ~6 sources
            },
        }
        if think is not None:
            payload["think"] = think
        return payload

    def _post(self, payload: dict) -> requests.Response:
        try:
            return requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        except requests.ConnectionError as exc:
            raise LLMError(
                f"Cannot reach Ollama at {self.host}. Is the Ollama app running?"
            ) from exc
        except requests.Timeout as exc:
            raise LLMError(f"Ollama took longer than {self.timeout:.0f} seconds.") from exc

    def complete(self, system: str, user: str) -> str:
        # Ask the model not to "think" first (faster). Models that don't support
        # the option reject it, so in that case we simply ask again without it.
        response = self._post(self._payload(system, user, think=False))
        if response.status_code == 400 and "think" in response.text.lower():
            response = self._post(self._payload(system, user, think=None))

        if response.status_code == 404:
            raise LLMError(
                f"Model {self.model!r} is not downloaded. Run:  ollama pull {self.model}"
            )
        if not response.ok:
            raise LLMError(f"Ollama error {response.status_code}: {response.text[:300]}")

        content = response.json().get("message", {}).get("content", "")
        return THINK_BLOCK.sub("", content).strip()