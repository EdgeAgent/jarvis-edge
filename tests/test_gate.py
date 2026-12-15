import unittest

from jarvis.gate import Gate, GateError


class TestGate(unittest.TestCase):
    def setUp(self):
        self.gate = Gate()
        self.calls = []
        self.action = self.gate.propose(
            kind="outreach", title="Send email to Nolan",
            effect=lambda: self.calls.append("ran") or "sent")

    def test_pending_cannot_execute(self):
        with self.assertRaises(GateError):
            self.gate.execute(self.action["id"])
        self.assertEqual(self.calls, [])

    def test_rejected_never_executes(self):
        self.gate.reject(self.action["id"])
        with self.assertRaises(GateError):
            self.gate.execute(self.action["id"])
        self.assertEqual(self.calls, [])
        # And it can never be revived.
        with self.assertRaises(GateError):
            self.gate.approve(self.action["id"])

    def test_approved_executes_exactly_once(self):
        self.gate.approve(self.action["id"])
        entry = self.gate.execute(self.action["id"])
        self.assertEqual(entry["result"], "sent")
        self.assertEqual(self.calls, ["ran"])
        with self.assertRaises(GateError):
            self.gate.execute(self.action["id"])
        self.assertEqual(self.calls, ["ran"])  # still exactly once

    def test_approve_twice_refused(self):
        self.gate.approve(self.action["id"])
        with self.assertRaises(GateError):
            self.gate.approve(self.action["id"])

    def test_unknown_action(self):
        with self.assertRaises(GateError):
            self.gate.execute("nope")

    def test_pending_listing(self):
        self.assertEqual([a["id"] for a in self.gate.pending()],
                         [self.action["id"]])
        self.gate.reject(self.action["id"])
        self.assertEqual(self.gate.pending(), [])


if __name__ == "__main__":
    unittest.main()
