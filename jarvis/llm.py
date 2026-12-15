"""THE SWAPPABLE BRAIN — the language-model backend behind the Brain.

The pattern (Kevin's call, 2026-12-14, from the swappable-brain
Jarvis builds): the deterministic Brain in brain.py is the
conversation core — routing, gating, repeat-back, memory grounding.
The *language model* it consults is a replaceable part behind this
interface, the same way Ears and Mouth are replaceable parts behind
theirs. Swap the model, keep the Jarvis.

Backends:

- :class:`QwenLocalLLM` — Kevin's own Qwen4-35B-A3B (Unsloth
  UD-Q4_K_M GGUF in ~/workspace/models/qwen4-35b-a3b), served by
  llama.cpp's ``llama-server`` as an OpenAI-compatible endpoint.
  Local, his weights, no outside service. This is the default
  (``llm_backend = "qwen"`` in config).
- :class:`OpenAICompatibleLLM` — the generic form: any endpoint
  speaking the OpenAI chat-completions API (another local server, a
  LAN host, a hosted one) via ``base_url`` / ``model`` / ``api_key``.
- :class:`FakeLLM` — deterministic test double.

Honesty rules, same as ears/mouth: a backend that cannot answer
raises :class:`BackendUnavailable` with the reason — it NEVER
fabricates text. The Brain treats that as "fall back to the
deterministic answer", so Jarvis with the model server down is
exactly today's Jarvis.

Grounding rule: the Brain only ever asks the model to compose an
answer *from recalled Memory-in-a-Box context* (brain.py principle
4: grounded or silent). The model never answers from its own
weights — if memory has nothing, the Brain admits it, model or not.

Hardware honesty: the Q4_K_M weights are ~35 GB on disk. Serving
them needs a host with enough RAM/VRAM to hold them — not this VM,
not the Acer hub (8 GB), not a Pi. The integration is built so it
runs the moment the model is served on a capable host; see
docs/LLM-BRAIN.md for the serve command.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Iterator, Sequence

DEFAULT_QWEN_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_QWEN_MODEL = "qwen4-35b-a3b-ud-q4_k_m"


class BackendUnavailable(RuntimeError):
    """The LLM backend cannot answer right now; the reason says why."""


@dataclass
class ChatMessage:
    role: str       # "system" | "user" | "assistant"
    content: str

    def as_dict(self) -> dict:
        return {"role": self.role, "content": self.content}


class LLMBackend:
    """One replaceable language-model brain. See module docstring."""

    name: str = "base"

    def available(self) -> tuple[bool, str]:
        raise NotImplementedError

    def complete(self, messages: Sequence[ChatMessage]) -> str:
        """One full completion. Raises BackendUnavailable, never fakes."""
        raise NotImplementedError

    def stream(self, messages: Sequence[ChatMessage]) -> Iterator[str]:
        """Yield completion text in chunks as it arrives.

        The Brain consumes complete() today (BrainReply.speech is one
        string); stream() is here for hosts that speak token-by-token.
        """
        raise NotImplementedError


class OpenAICompatibleLLM(LLMBackend):
    """Any OpenAI-chat-completions endpoint, over stdlib urllib.

    ``opener`` is injectable for tests (same call shape as
    urllib.request.urlopen); production leaves it None.
    """

    name = "openai-compatible"

    def __init__(self, base_url: str, model: str,
                 temperature: float = 0.7, api_key: str = "",
                 timeout_s: float = 120.0,
                 opener: Callable | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.api_key = api_key
        self.timeout_s = timeout_s
        self._opener = opener or urllib.request.urlopen

    # ------------------------------------------------------------------
    def _request(self, path: str, payload: dict | None,
                 timeout: float) -> object:
        url = f"{self.base_url}{path}"
        data = None
        headers = {"Content-Type": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(
            url, data=data, headers=headers,
            method="POST" if payload is not None else "GET")
        try:
            return self._opener(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            raise BackendUnavailable(
                f"{self.name} endpoint answered HTTP {exc.code} "
                f"at {url}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise BackendUnavailable(
                f"{self.name} endpoint unreachable at {url}: {exc}") from exc

    def available(self) -> tuple[bool, str]:
        try:
            with self._request("/models", None, timeout=5.0) as resp:
                status = getattr(resp, "status", 200)
                if status == 200:
                    return True, f"{self.name} endpoint live at {self.base_url}"
                return False, f"{self.name} endpoint answered HTTP {status}"
        except BackendUnavailable as exc:
            return False, str(exc)

    def _payload(self, messages: Sequence[ChatMessage],
                 stream: bool) -> dict:
        return {"model": self.model,
                "messages": [m.as_dict() for m in messages],
                "temperature": self.temperature,
                "stream": stream}

    def complete(self, messages: Sequence[ChatMessage]) -> str:
        with self._request("/chat/completions",
                           self._payload(messages, stream=False),
                           timeout=self.timeout_s) as resp:
            try:
                body = json.loads(resp.read().decode("utf-8"))
                content = body["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise BackendUnavailable(
                    f"{self.name} endpoint returned an unreadable "
                    f"completion: {exc}") from exc
        if not isinstance(content, str) or not content.strip():
            raise BackendUnavailable(
                f"{self.name} endpoint returned an empty completion")
        return content.strip()

    def stream(self, messages: Sequence[ChatMessage]) -> Iterator[str]:
        with self._request("/chat/completions",
                           self._payload(messages, stream=True),
                           timeout=self.timeout_s) as resp:
            for raw in resp:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0].get("delta", {})
                except (ValueError, KeyError, IndexError, TypeError):
                    continue  # a malformed chunk is skipped, never faked
                text = delta.get("content")
                if text:
                    yield text


class QwenLocalLLM(OpenAICompatibleLLM):
    """Kevin's local Qwen4-35B-A3B via llama-server. See module docstring."""

    name = "qwen-local"

    def __init__(self, base_url: str = DEFAULT_QWEN_BASE_URL,
                 model: str = DEFAULT_QWEN_MODEL,
                 temperature: float = 0.7, timeout_s: float = 120.0,
                 opener: Callable | None = None):
        super().__init__(base_url=base_url, model=model,
                         temperature=temperature, api_key="",
                         timeout_s=timeout_s, opener=opener)


class FakeLLM(LLMBackend):
    """Deterministic test double: records what it was asked, answers
    with a canned reply (or a marker naming the last user message)."""

    name = "fake"

    def __init__(self, reply: str | None = None):
        self.reply = reply
        self.calls: list[list[ChatMessage]] = []

    def available(self) -> tuple[bool, str]:
        return True, "fake backend always available"

    def _answer(self, messages: Sequence[ChatMessage]) -> str:
        self.calls.append(list(messages))
        if self.reply is not None:
            return self.reply
        last = messages[-1].content if messages else ""
        return f"fake answer to: {last}"

    def complete(self, messages: Sequence[ChatMessage]) -> str:
        return self._answer(messages)

    def stream(self, messages: Sequence[ChatMessage]) -> Iterator[str]:
        text = self._answer(messages)
        yield text


def build_llm_backend(config) -> LLMBackend | None:
    """The factory the CLI builds the Brain's model with.

    ``config.llm_backend``: "qwen" (default) → Kevin's local Qwen;
    "openai-compatible" → the generic endpoint from the config's
    llm_base_url/llm_model/llm_api_key; "none" → no model at all, the
    deterministic Brain exactly as it has always run.
    """
    kind = (getattr(config, "llm_backend", "qwen") or "none").lower()
    if kind == "none":
        return None
    if kind == "qwen":
        return QwenLocalLLM(
            base_url=config.llm_base_url or DEFAULT_QWEN_BASE_URL,
            model=config.llm_model or DEFAULT_QWEN_MODEL,
            temperature=config.llm_temperature,
            timeout_s=config.llm_timeout_s)
    if kind == "openai-compatible":
        return OpenAICompatibleLLM(
            base_url=config.llm_base_url,
            model=config.llm_model,
            temperature=config.llm_temperature,
            api_key=config.llm_api_key,
            timeout_s=config.llm_timeout_s)
    raise ValueError(f"unknown llm_backend {kind!r} "
                     "(expected 'qwen', 'openai-compatible' or 'none')")
