"""Pairing-token tests for the phone-client server (panel fix A9).

Loopback with no token keeps the old open behaviour (only this
machine can reach it). With a token set — the required setup before
any LAN bind — requests without it, or with the wrong one, get 401
on every endpoint, including the gate.
"""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from jarvis.brain import Brain
from jarvis.gate import Gate
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.scheduler import ScheduleBook
from jarvis.server import PAIRING_HEADER, serve

TOKEN = "test-pairing-token"


class TestPairingToken(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        gate = Gate()
        brain = Brain(memory=LocalFallbackMemory(Path(tmp) / "f.jsonl"),
                      gate=gate,
                      schedule_book=ScheduleBook(Path(tmp) / "s.json"),
                      executor=lambda plan: "done")
        cls.server = serve(brain, gate, "127.0.0.1", 0, pairing_token=TOKEN)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def _req(self, method, path, payload=None, token=None):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers[PAIRING_HEADER] = token
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def test_no_token_is_401(self):
        code, _ = self._req("GET", "/health")
        self.assertEqual(code, 401)

    def test_wrong_token_is_401(self):
        code, _ = self._req("POST", "/say", {"text": "hi"}, token="nope")
        self.assertEqual(code, 401)

    def test_gate_endpoint_is_protected_too(self):
        code, _ = self._req("GET", "/gate")
        self.assertEqual(code, 401)

    def test_right_token_works(self):
        code, out = self._req("GET", "/health", token=TOKEN)
        self.assertEqual(code, 200)
        self.assertTrue(out["ok"])
        code, out = self._req("POST", "/say",
                              {"text": "what do you know about SquaresUp?"},
                              token=TOKEN)
        self.assertEqual(code, 200)
        self.assertIn("reply", out)


if __name__ == "__main__":
    unittest.main()


class TestFailClosedBind(unittest.TestCase):
    """Round 2 (panel item 2): a non-loopback bind with an empty token
    refuses to start; loopback with no token stays allowed."""

    def _parts(self):
        tmp = tempfile.mkdtemp()
        gate = Gate()
        brain = Brain(memory=LocalFallbackMemory(Path(tmp) / "f.jsonl"),
                      gate=gate,
                      schedule_book=ScheduleBook(Path(tmp) / "s.json"),
                      executor=lambda plan: "done")
        return brain, gate

    def test_lan_bind_empty_token_refused(self):
        brain, gate = self._parts()
        with self.assertRaises(ValueError) as ctx:
            serve(brain, gate, "0.0.0.0", 0, pairing_token="")
        self.assertIn("pairing token", str(ctx.exception))

    def test_lan_bind_with_token_starts_and_authorises(self):
        brain, gate = self._parts()
        server = serve(brain, gate, "0.0.0.0", 0, pairing_token=TOKEN)
        try:
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever,
                                      daemon=True)
            thread.start()
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/health",
                headers={PAIRING_HEADER: TOKEN})
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
        finally:
            server.shutdown()
            server.server_close()

    def test_loopback_empty_token_allowed(self):
        brain, gate = self._parts()
        server = serve(brain, gate, "127.0.0.1", 0, pairing_token="")
        server.server_close()
