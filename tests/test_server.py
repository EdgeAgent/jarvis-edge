import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from jarvis.brain import Brain
from jarvis.gate import Gate
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.scheduler import ScheduleBook
from jarvis.server import serve


class TestPhoneClientServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        cls.gate = Gate()
        brain = Brain(memory=LocalFallbackMemory(Path(tmp) / "f.jsonl"),
                      gate=cls.gate,
                      schedule_book=ScheduleBook(Path(tmp) / "s.json"),
                      executor=lambda plan: "done")
        cls.server = serve(brain, cls.gate, "127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def _req(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode())

    def test_health(self):
        out = self._req("GET", "/health")
        self.assertTrue(out["ok"])

    def test_say_round_trip(self):
        out = self._req("POST", "/say",
                        {"text": "what do you know about SquaresUp?"})
        self.assertIn("reply", out)
        self.assertIn("don't have that in memory", out["reply"])

    def test_gate_flow_over_http(self):
        out = self._req("POST", "/say",
                        {"text": "send an email to Nolan about the demo"})
        self.assertTrue(out["awaiting_confirmation"])
        out = self._req("POST", "/say", {"text": "yes"})
        action_id = out["gate_action_id"]
        self.assertIsNotNone(action_id)
        queue = self._req("GET", "/gate")
        self.assertEqual([a["id"] for a in queue["pending"]], [action_id])
        done = self._req("POST", "/gate/approve", {"id": action_id})
        self.assertEqual(done["executed"], action_id)


if __name__ == "__main__":
    unittest.main()
