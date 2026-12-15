"""The swappable brain (llm.py): Qwen-by-default backend, config
selection, honest failure, and the Brain's grounded use of it.

No real inference anywhere in here: the OpenAI-compatible backend is
fed a fake opener, and the Brain is fed FakeLLM / a down backend.
"""

import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from jarvis.brain import Brain
from jarvis.config import JarvisConfig
from jarvis.gate import Gate
from jarvis.llm import (DEFAULT_QWEN_BASE_URL, DEFAULT_QWEN_MODEL,
                        BackendUnavailable, ChatMessage, FakeLLM,
                        LLMBackend, OpenAICompatibleLLM, QwenLocalLLM,
                        build_llm_backend)
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.scheduler import ScheduleBook


class _FakeResponse:
    """The slice of an http.client.HTTPResponse the backend uses."""

    def __init__(self, body: bytes = b"", lines=(), status: int = 200):
        self._body = body
        self._lines = list(lines)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body

    def __iter__(self):
        return iter(self._lines)


def _completion_opener(content="hello from the model", capture=None):
    def opener(request, timeout=None):
        if capture is not None:
            capture["url"] = request.full_url
            capture["payload"] = json.loads(request.data.decode("utf-8"))
        body = json.dumps({"choices": [
            {"message": {"role": "assistant", "content": content}}]})
        return _FakeResponse(body=body.encode("utf-8"))
    return opener


MSGS = [ChatMessage("user", "say hello")]


class TestOpenAICompatibleBackend(unittest.TestCase):
    def test_complete_parses_and_posts_openai_shape(self):
        capture = {}
        backend = OpenAICompatibleLLM(
            "http://host.test/v1/", "some-model", temperature=0.3,
            opener=_completion_opener(capture=capture))
        self.assertEqual(backend.complete(MSGS), "hello from the model")
        self.assertEqual(capture["url"], "http://host.test/v1/chat/completions")
        self.assertEqual(capture["payload"]["model"], "some-model")
        self.assertEqual(capture["payload"]["temperature"], 0.3)
        self.assertEqual(capture["payload"]["messages"],
                         [{"role": "user", "content": "say hello"}])
        self.assertFalse(capture["payload"]["stream"])

    def test_stream_yields_deltas_until_done(self):
        lines = [
            b'data: {"choices": [{"delta": {"content": "Hel"}}]}',
            b'data: {"choices": [{"delta": {"content": "lo"}}]}',
            b'data: {"choices": [{"delta": {}}]}',
            b'data: [DONE]',
            b'data: {"choices": [{"delta": {"content": "LATE"}}]}',
        ]

        def opener(request, timeout=None):
            return _FakeResponse(lines=lines)

        backend = OpenAICompatibleLLM("http://host.test/v1", "m",
                                      opener=opener)
        self.assertEqual("".join(backend.stream(MSGS)), "Hello")

    def test_available_true_and_false(self):
        ok = OpenAICompatibleLLM(
            "http://host.test/v1", "m",
            opener=lambda req, timeout=None: _FakeResponse())
        live, _ = ok.available()
        self.assertTrue(live)

        def dead(request, timeout=None):
            raise urllib.error.URLError("connection refused")

        down = OpenAICompatibleLLM("http://host.test/v1", "m", opener=dead)
        live, reason = down.available()
        self.assertFalse(live)
        self.assertIn("unreachable", reason)

    def test_complete_http_error_is_honest_failure(self):
        def opener(request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url, 500, "boom", None, None)

        backend = OpenAICompatibleLLM("http://host.test/v1", "m",
                                      opener=opener)
        with self.assertRaises(BackendUnavailable):
            backend.complete(MSGS)

    def test_complete_garbage_body_is_honest_failure(self):
        backend = OpenAICompatibleLLM(
            "http://host.test/v1", "m",
            opener=lambda req, timeout=None: _FakeResponse(body=b"nope"))
        with self.assertRaises(BackendUnavailable):
            backend.complete(MSGS)


class TestQwenAndFactory(unittest.TestCase):
    def test_qwen_defaults_point_at_llama_server(self):
        qwen = QwenLocalLLM()
        self.assertEqual(qwen.base_url, DEFAULT_QWEN_BASE_URL)
        self.assertEqual(qwen.model, DEFAULT_QWEN_MODEL)
        self.assertEqual(qwen.name, "qwen-local")

    def test_factory_default_is_qwen(self):
        backend = build_llm_backend(JarvisConfig())
        self.assertIsInstance(backend, QwenLocalLLM)

    def test_factory_config_overrides(self):
        config = JarvisConfig(llm_base_url="http://192.168.1.50:8080/v1",
                              llm_model="custom-name", llm_temperature=0.1)
        backend = build_llm_backend(config)
        self.assertEqual(backend.base_url, "http://192.168.1.50:8080/v1")
        self.assertEqual(backend.model, "custom-name")
        self.assertEqual(backend.temperature, 0.1)

    def test_factory_none_keeps_deterministic_brain(self):
        self.assertIsNone(build_llm_backend(
            JarvisConfig(llm_backend="none")))

    def test_factory_openai_compatible_carries_key(self):
        config = JarvisConfig(llm_backend="openai-compatible",
                              llm_base_url="https://api.example/v1",
                              llm_model="hosted", llm_api_key="k")
        backend = build_llm_backend(config)
        self.assertIsInstance(backend, OpenAICompatibleLLM)
        self.assertNotIsInstance(backend, QwenLocalLLM)
        self.assertEqual(backend.api_key, "k")

    def test_factory_unknown_backend_raises(self):
        with self.assertRaises(ValueError):
            build_llm_backend(JarvisConfig(llm_backend="skynet"))

    def test_config_json_round_trip(self):
        tmp = Path(tempfile.mkdtemp()) / "config.json"
        tmp.write_text(json.dumps(
            {"llm_backend": "qwen", "llm_base_url": "http://h:1/v1"}),
            encoding="utf-8")
        config = JarvisConfig.load(tmp)
        self.assertEqual(config.llm_backend, "qwen")
        self.assertEqual(config.llm_base_url, "http://h:1/v1")
        self.assertEqual(config.llm_temperature, 0.7)


class _DownLLM(LLMBackend):
    name = "down"

    def available(self):
        return False, "server not running"

    def complete(self, messages):
        raise BackendUnavailable("server not running")

    def stream(self, messages):
        raise BackendUnavailable("server not running")


def make_brain(llm=None):
    tmp = tempfile.mkdtemp()
    return Brain(
        memory=LocalFallbackMemory(Path(tmp) / "facts.jsonl"),
        gate=Gate(),
        schedule_book=ScheduleBook(Path(tmp) / "sched.json"),
        llm=llm)


class TestBrainUsesSwappableBrain(unittest.TestCase):
    def test_memory_answer_composed_by_model_from_context_only(self):
        fake = FakeLLM(reply="SquaresUp costs 79 dollars a month.")
        brain = make_brain(llm=fake)
        brain.handle("remember that SquaresUp costs 79 dollars a month")
        reply = brain.handle("what do you know about SquaresUp?")
        self.assertEqual(reply.speech, "SquaresUp costs 79 dollars a month.")
        self.assertEqual(len(fake.calls), 1)
        asked = fake.calls[0][-1].content
        self.assertIn("79 dollars", asked)  # the model saw the memory

    def test_no_memory_means_model_is_never_asked(self):
        fake = FakeLLM()
        brain = make_brain(llm=fake)
        reply = brain.handle("what is the capital of France?")
        self.assertIn("don't have that in memory", reply.speech)
        self.assertEqual(fake.calls, [])  # grounded or silent, still

    def test_down_model_falls_back_to_deterministic_answer(self):
        brain = make_brain(llm=_DownLLM())
        brain.handle("remember that SquaresUp costs 79 dollars a month")
        reply = brain.handle("what do you know about SquaresUp?")
        self.assertIn("79 dollars", reply.speech)

    def test_no_model_wired_is_the_original_brain(self):
        brain = make_brain()
        brain.handle("remember that SquaresUp costs 79 dollars a month")
        reply = brain.handle("what do you know about SquaresUp?")
        self.assertIn("79 dollars", reply.speech)


if __name__ == "__main__":
    unittest.main()
