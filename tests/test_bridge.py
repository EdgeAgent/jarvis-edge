"""Pip bridge tests (build round, 2026-12-01).

Under test, from the spec's BRIDGE / FEED TRANSPORT section: the
work-order/response shape, the id doubling as the idempotency key,
the gate_action_id requirement for gated capabilities, and the
honest DOWN for pip-bridge capabilities with no host session.
"""
import tempfile
import unittest
from pathlib import Path

from jarvis.bridge import Bridge
from jarvis.gate import Gate
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.scheduler import ScheduleBook


class TestBridge(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.memory = LocalFallbackMemory(tmp / "facts.jsonl")
        self.book = ScheduleBook(tmp / "schedule.json")
        self.bridge = Bridge(memory=self.memory, schedule_book=self.book,
                             seen_path=tmp / "seen.json")

    def test_memory_store_round_trip_with_read_back(self):
        out = self.bridge.handle({
            "id": "t1", "capability": "memory-store",
            "args": {"entity": "kevin", "claim": "likes tea",
                     "source": "test"}})
        self.assertEqual(out["status"], "done")
        self.assertTrue(out["verification"]["claim_present"])

    def test_duplicate_id_does_not_execute_twice(self):
        order = {"id": "t2", "capability": "memory-store",
                 "args": {"entity": "kevin", "claim": "once only",
                          "source": "test"}}
        self.bridge.handle(order)
        again = self.bridge.handle(order)
        self.assertTrue(again["duplicate"])
        facts = [f for f in self.memory.facts()
                 if "once only" in str(f.get("claim", ""))]
        self.assertEqual(len(facts), 1)

    def test_pip_bridge_capability_is_down_without_host(self):
        out = self.bridge.handle({"id": "t3", "capability": "web-search",
                                  "args": {"query": "x"}})
        self.assertEqual(out["status"], "down")
        self.assertIsNone(out["result"])

    def test_gated_capability_requires_gate_action_id(self):
        out = self.bridge.handle({"id": "t4", "capability": "outreach",
                                  "args": {}})
        self.assertEqual(out["status"], "failed")
        self.assertIn("gate_action_id", out["error"])

    def test_gated_capability_with_approved_gate_and_host(self):
        gate = Gate()
        action = gate.propose(kind="outreach", title="send one email")
        gate.approve(action["id"])
        bridge = Bridge(memory=self.memory, gate=gate,
                        pip_executor=lambda name, args: {"sent": True})
        out = bridge.handle({"id": "t5", "capability": "outreach",
                             "args": {}, "gate_action_id": action["id"]})
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["result"], {"sent": True})

    def test_unknown_capability_fails(self):
        out = self.bridge.handle({"id": "t6", "capability": "warp",
                                  "args": {}})
        self.assertEqual(out["status"], "failed")

    def test_missing_id_fails(self):
        out = self.bridge.handle({"capability": "memory-recall",
                                  "args": {}})
        self.assertEqual(out["status"], "failed")


class TestBridgeGateFixRound(unittest.TestCase):
    """Panel fix round 2026-12-01 (G1–G4): the gate findings were
    proven by the panel by EXECUTING the shipped construction, so
    these tests execute it the same way — no hand-waved wiring."""

    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.tmp = tmp
        self.memory = LocalFallbackMemory(tmp / "facts.jsonl")
        self.book = ScheduleBook(tmp / "schedule.json")

    def _approved(self, gate, kind, effect=None):
        action = gate.propose(kind=kind, title=f"{kind} action",
                              effect=effect)
        gate.approve(action["id"])
        return action["id"]

    def test_cli_style_construction_refuses_gated_order(self):
        # G1: exactly how cli.py used to build the bridge — no Gate.
        # A made-up gate_action_id must REFUSE, never report done.
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        seen_path=self.tmp / "seen.json",
                        pip_executor=lambda name, args: {"ran": True})
        out = bridge.handle({"id": "g1", "capability": "schedule",
                             "args": {"title": "x",
                                      "when": "2999-01-01T09:00:00"},
                             "gate_action_id": "totally-made-up"})
        self.assertEqual(out["status"], "failed")
        self.assertIn("no approval gate", out["error"])
        self.assertEqual(self.book._load(), [])

    def test_gate_action_kind_must_match_capability(self):
        # G2: one approval for 'web' must not run commerce or build.
        gate = Gate()
        web_id = self._approved(gate, "web")
        bridge = Bridge(gate=gate,
                        pip_executor=lambda name, args: {"ran": True})
        for cap_name in ("commerce", "build"):
            out = bridge.handle({"id": f"g2-{cap_name}",
                                 "capability": cap_name, "args": {},
                                 "gate_action_id": web_id})
            self.assertEqual(out["status"], "failed")
            self.assertIn("never transfers across kinds", out["error"])
        # And the mismatched attempts did not consume the approval.
        self.assertEqual(gate.get(web_id)["status"], "approved")

    def test_approval_is_consumed_exactly_once(self):
        gate = Gate()
        calls = []
        action_id = self._approved(gate, "outreach")
        bridge = Bridge(
            gate=gate,
            pip_executor=lambda name, args: calls.append(name)
            or {"sent": True})
        order = {"id": "g3", "capability": "outreach", "args": {},
                 "gate_action_id": action_id}
        out = bridge.handle(order)
        self.assertEqual(out["status"], "done")
        self.assertEqual(gate.get(action_id)["status"], "executed")
        self.assertEqual(len(gate.executed_log), 1)
        # A second order reusing the same approval must refuse — the
        # status is now 'executed', which is not an accepted status.
        out2 = bridge.handle({"id": "g3-again", "capability": "outreach",
                              "args": {}, "gate_action_id": action_id})
        self.assertEqual(out2["status"], "failed")
        self.assertEqual(calls, ["outreach"])  # executor ran once only

    def test_gate_effect_runs_once_and_bridge_does_not_repeat_it(self):
        gate = Gate()
        ran = []
        action_id = self._approved(
            gate, "schedule", effect=lambda: ran.append(1) or "booked")
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        gate=gate)
        out = bridge.handle({"id": "g4", "capability": "schedule",
                             "args": {"title": "x",
                                      "when": "2999-01-01T09:00:00"},
                             "gate_action_id": action_id})
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["result"], "booked")
        self.assertEqual(ran, [1])
        self.assertEqual(self.book._load(), [])  # bridge did not re-book

    def test_down_and_failed_do_not_poison_the_order_id(self):
        # G3: an order that answered failed/down must execute when
        # resubmitted once an executor + approval exist — through the
        # SAME on-disk ledger, so the poison would persist if real.
        seen = self.tmp / "seen.json"
        order = {"id": "g5", "capability": "outreach", "args": {}}
        bare = Bridge(memory=self.memory, seen_path=seen)
        self.assertEqual(bare.handle(order)["status"], "failed")
        gate = Gate()
        action_id = self._approved(gate, "outreach")
        full = Bridge(gate=gate, seen_path=seen,
                      pip_executor=lambda name, args: {"sent": True})
        out = full.handle({**order, "gate_action_id": action_id})
        self.assertEqual(out["status"], "done")
        self.assertNotIn("duplicate", out)
        # ...and now that it executed, the id IS ledgered: a repeat
        # is a duplicate and does not execute twice.
        again = full.handle({**order, "gate_action_id": action_id})
        self.assertTrue(again["duplicate"])

    def test_down_pip_order_leaves_approval_unconsumed(self):
        gate = Gate()
        action_id = self._approved(gate, "outreach")
        bridge = Bridge(gate=gate)  # no pip executor
        out = bridge.handle({"id": "g6", "capability": "outreach",
                             "args": {}, "gate_action_id": action_id})
        self.assertEqual(out["status"], "down")
        self.assertEqual(gate.get(action_id)["status"], "approved")

    def test_schedule_books_from_text_args_with_read_back(self):
        # G4: a schedule order books what its args say — and the
        # booking is read back out of the book, not just claimed.
        gate = Gate()
        action_id = self._approved(gate, "schedule")
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        gate=gate)
        out = bridge.handle({
            "id": "g7", "capability": "schedule",
            "args": {"text": "remind me tomorrow at 9 am to call Nolan"},
            "gate_action_id": action_id})
        self.assertEqual(out["status"], "done")
        self.assertEqual(
            out["verification"]["gate"]["gate_action_id"], action_id)
        self.assertTrue(out["verification"]["detail"]["read_back"])
        items = self.book._load()
        self.assertEqual(len(items), 1)
        self.assertIn("call Nolan", items[0]["title"])

    def test_schedule_books_from_structured_args(self):
        gate = Gate()
        action_id = self._approved(gate, "schedule")
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        gate=gate)
        out = bridge.handle({
            "id": "g8", "capability": "schedule",
            "args": {"title": "Call Nolan", "when": "2999-01-01T09:00:00",
                     "kind": "reminder"},
            "gate_action_id": action_id})
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["result"]["title"], "Call Nolan")

    def test_schedule_with_no_bookable_args_fails(self):
        gate = Gate()
        action_id = self._approved(gate, "schedule")
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        gate=gate)
        out = bridge.handle({"id": "g9", "capability": "schedule",
                             "args": {}, "gate_action_id": action_id})
        self.assertEqual(out["status"], "failed")
        self.assertIn("nothing was booked", out["error"])
        self.assertEqual(self.book._load(), [])


class TestBridgePanelR1(unittest.TestCase):
    """Panel R1 (fix-round re-score, 2026-12-01): a failed LOCAL
    execution must not consume Kevin's approval. The pip-bridge path
    already established executability before gate.execute(); the
    local path consumed first and failed second — an unbookable
    schedule order burned the tap. These tests reproduce the panel's
    own probe and pin the mirrored ordering."""

    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.memory = LocalFallbackMemory(tmp / "facts.jsonl")
        self.book = ScheduleBook(tmp / "schedule.json")

    def _approved(self, gate, kind, effect=None):
        action = gate.propose(kind=kind, title=f"{kind} action",
                              effect=effect)
        gate.approve(action["id"])
        return action["id"]

    def test_unbookable_schedule_order_leaves_approval_reusable(self):
        # The panel's probe: an unbookable schedule order failed —
        # and (pre-fix) the approval was already 'executed'.
        gate = Gate()
        action_id = self._approved(gate, "schedule")
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        gate=gate)
        out = bridge.handle({"id": "r1-a", "capability": "schedule",
                             "args": {}, "gate_action_id": action_id})
        self.assertEqual(out["status"], "failed")
        self.assertIn("nothing was booked", out["error"])
        self.assertEqual(self.book._load(), [])
        # The tap was NOT spent: the approval is still approved…
        self.assertEqual(gate.get(action_id)["status"], "approved")
        self.assertEqual(gate.executed_log, [])
        # …and the SAME approval runs a corrected order to done.
        out2 = bridge.handle({
            "id": "r1-b", "capability": "schedule",
            "args": {"text": "remind me tomorrow at 9 am to call Nolan"},
            "gate_action_id": action_id})
        self.assertEqual(out2["status"], "done")
        self.assertEqual(gate.get(action_id)["status"], "executed")
        items = self.book._load()
        self.assertEqual(len(items), 1)
        self.assertIn("call Nolan", items[0]["title"])

    def test_unwired_local_executor_down_leaves_approval_unconsumed(self):
        gate = Gate()
        action_id = self._approved(gate, "schedule")
        bridge = Bridge(memory=self.memory, gate=gate)  # no schedule book
        out = bridge.handle({
            "id": "r1-c", "capability": "schedule",
            "args": {"title": "x", "when": "2999-01-01T09:00:00"},
            "gate_action_id": action_id})
        self.assertEqual(out["status"], "down")
        self.assertIn("approval left unconsumed", out["error"])
        self.assertEqual(gate.get(action_id)["status"], "approved")

    def test_effect_carrying_approval_is_the_execution_no_preflight(self):
        # When the approved action carries its own effect, running
        # the effect IS the execution — pre-flighting the bridge's
        # capability args must not block it (the args may be empty;
        # the effect is the approved work).
        gate = Gate()
        ran = []
        action_id = self._approved(
            gate, "schedule", effect=lambda: ran.append(1) or "booked")
        bridge = Bridge(memory=self.memory, schedule_book=self.book,
                        gate=gate)
        out = bridge.handle({"id": "r1-d", "capability": "schedule",
                             "args": {}, "gate_action_id": action_id})
        self.assertEqual(out["status"], "done")
        self.assertEqual(out["result"], "booked")
        self.assertEqual(ran, [1])
        self.assertEqual(gate.get(action_id)["status"], "executed")


if __name__ == "__main__":
    unittest.main()
