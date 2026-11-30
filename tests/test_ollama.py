import pytest
import requests

from finrag.llm.base import LLMError
from finrag.llm.ollama import OllamaClient


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._payload


def test_returns_answer_without_think_block(monkeypatch):
    sent = []

    def fake_post(url, json, timeout):
        sent.append(json)
        return FakeResponse(200, {"message": {"content": "<think>hmm</think>\nThe answer [1]."}})

    monkeypatch.setattr(requests, "post", fake_post)
    reply = OllamaClient("http://localhost:11434", "qwen3.5:4b").complete("rules", "question")

    assert reply == "The answer [1]."
    assert sent[0]["options"]["temperature"] == 0
    assert sent[0]["think"] is False


def test_retries_without_think_option(monkeypatch):
    sent = []

    def fake_post(url, json, timeout):
        sent.append(json)
        if "think" in json:
            return FakeResponse(400, text='{"error":"model does not support thinking"}')
        return FakeResponse(200, {"message": {"content": "ok"}})

    monkeypatch.setattr(requests, "post", fake_post)
    assert OllamaClient("http://x", "llama3.2:3b").complete("s", "u") == "ok"
    assert "think" not in sent[1]


def test_missing_model_gives_helpful_error(monkeypatch):
    monkeypatch.setattr(requests, "post", lambda url, json, timeout: FakeResponse(404, text="not found"))
    with pytest.raises(LLMError, match="ollama pull"):
        OllamaClient("http://x", "qwen3.5:4b").complete("s", "u")


def test_ollama_not_running(monkeypatch):
    def fake_post(url, json, timeout):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(LLMError, match="Is the Ollama app running"):
        OllamaClient("http://x", "m").complete("s", "u")