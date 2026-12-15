"""Voice binding tests (voice-binding round, 2026-12-01).

Under test, per the fix-round panel's conditions R1/R2 and the
research report's fast-path rule:
- fast-path commands (HUD navigation, core state, status reads)
  fire directly and NEVER touch the gate or the bridge;
- gated voice work routes bridge + HOST gate: the binder shares
  the Brain's Gate instance, proposes there on Kevin's spoken yes,
  and executes only through the bridge on Kevin's tap;
- with no host gate reachable, gated voice commands refuse plainly;
- the binder never constructs a Gate of its own.
"""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from jarvis.brain import Brain
from jarvis.bridge import Bridge
from jarvis.gate import Gate
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.scheduler import ScheduleBook
from jarvis.server import serve
from jarvis.voice import SLICES, RecordingHud, VoiceBinder


class FakeClock:
    def __init__(self, step=0.05):
        self.t = 1000.0
        self.step = step

    def __call__(self):
        self.t += self.step
        return self.t


class ExplodingBrain:
    """A brain that fails the test if the binder consults it."""

    gate = None
    _pending = None

    def handle(self, text):  # pragma: no cover - must never run
        raise AssertionError("fast path consulted the brain")


class TestFastPath(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.gate = Gate()
        self.brain = Brain(
            memory=LocalFallbackMemory(tmp / "f.jsonl"), gate=self.gate,
            schedule_book=ScheduleBook(tmp / "s.json"),
            executor=lambda plan: "done")
        self.hud = RecordingHud()
        self.binder = VoiceBinder(self.brain, hud=self.hud,
                                  clock=FakeClock())

    def test_open_named_slices(self):
        for words, slice_id in (("open Brain", "brain"),
                                ("open Pipelines", "pipelines"),
                                ("open Connections", "connections"),
                                ("show me System", "system"),
                                ("open Agents", "agents"),
                                ("bring up the Vault", "vault")):
            out = self.binder.handle(words)
            self.assertEqual(out.route, "fast-path", words)
            self.assertEqual(out.hud_commands,
                             [{"cmd": "open", "slice": slice_id}], words)
        # The driver received the same commands the result carried.
        self.assertEqual(len(self.hud.commands), 6)

    def test_open_with_subsection_goes_to_dashboard(self):
        out = self.binder.handle("open Connections mail")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "dashboard", "slice": "connections",
                           "sub": "MAIL"}])
        out = self.binder.handle("show me the graph in Brain")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "dashboard", "slice": "brain",
                           "sub": "GRAPH"}])
        out = self.binder.handle("open Brain people")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "dashboard", "slice": "brain",
                           "sub": "PEOPLE"}])

    def test_go_home(self):
        out = self.binder.handle("go home")
        self.assertEqual(out.route, "fast-path")
        self.assertEqual(out.hud_commands, [{"cmd": "home"}])

    def test_core_commands(self):
        out = self.binder.handle("stop talking")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "setCore", "state": "idle"}])
        self.assertTrue(out.control["stop_speaking"])
        out = self.binder.handle("go to sleep")
        self.assertTrue(out.control["sleep"])
        out = self.binder.handle("wake up")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "setCore", "state": "listening"}])
        out = self.binder.handle("stop everything")
        self.assertTrue(out.control["stop_all"])

    def test_status_reads(self):
        action = self.gate.propose(kind="outreach", title="send the thing")
        out = self.binder.handle("what's waiting on me")
        self.assertEqual(out.route, "fast-path")
        self.assertIn("send the thing", out.speech)
        self.gate.reject(action["id"])
        out = self.binder.handle("what's waiting on me")
        self.assertIn("gate is clear", out.speech)
        out = self.binder.handle("what's running")
        self.assertIn("Nothing is booked", out.speech)

    def test_say_that_again_repeats_last_speech(self):
        self.binder.handle("open Brain")
        out = self.binder.handle("say that again")
        self.assertEqual(out.speech, "Opening BRAIN.")
        self.assertTrue(out.control["repeat"])

    def test_fast_path_never_touches_gate_or_bridge(self):
        calls = []
        real_handle = self.binder.bridge.handle
        self.binder.bridge.handle = \
            lambda order: calls.append(order) or real_handle(order)
        for words in ("open Brain", "open Pipelines", "go home",
                      "stop talking", "wake up", "go to sleep",
                      "what's waiting on me", "what's running",
                      "say that again", "open Connections mail"):
            out = self.binder.handle(words)
            self.assertEqual(out.route, "fast-path", words)
            self.assertLess(out.elapsed_ms, 800, words)
        self.assertEqual(calls, [])  # bridge never invoked
        self.assertEqual(self.gate.pending(), [])
        self.assertEqual(self.gate.executed_log, [])
        self.assertEqual(self.binder._orders, {})

    def test_fast_path_does_not_consult_the_brain(self):
        gate = Gate()
        brain = ExplodingBrain()
        brain.gate = gate
        binder = VoiceBinder(brain, bridge=Bridge(gate=gate),
                             clock=FakeClock())
        out = binder.handle("open Brain")
        self.assertEqual(out.route, "fast-path")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "open", "slice": "brain"}])

    def test_slice_table_mirrors_the_hud(self):
        # The ten slices of hud.js, no more, no fewer.
        self.assertEqual(sorted(SLICES),
                         ["agents", "brain", "connections", "deliverables",
                          "goals", "pipelines", "skills", "soul", "system",
                          "vault"])
        for spec in SLICES.values():
            self.assertTrue(spec["subs"])


class TestGatedVoiceFlow(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.gate = Gate()
        self.brain = Brain(
            memory=LocalFallbackMemory(tmp / "f.jsonl"), gate=self.gate,
            schedule_book=ScheduleBook(tmp / "s.json"),
            executor=lambda plan: "done")
        self.calls = []
        self.binder = VoiceBinder(
            self.brain, clock=FakeClock(),
            pip_executor=lambda name, args: self.calls.append((name, args))
            or {"ran": name})

    def test_binder_shares_the_host_gate(self):
        self.assertIs(self.binder.gate, self.gate)
        self.assertIs(self.binder.bridge.gate, self.gate)

    def test_mismatched_bridge_gate_is_rejected(self):
        foreign = Bridge(gate=Gate())
        with self.assertRaises(ValueError):
            VoiceBinder(self.brain, bridge=foreign)

    def test_full_loop_voice_to_bridge_on_kevins_tap(self):
        out = self.binder.handle("send an email to Nolan about the demo")
        self.assertEqual(out.route, "gated")
        self.assertTrue(out.awaiting_confirmation)
        self.assertEqual(self.calls, [])  # nothing ran on the ask
        out = self.binder.handle("yes")
        action_id = out.gate_action_id
        self.assertIsNotNone(action_id)
        # The proposal sits at the HOST gate, unexecuted, effect-less.
        action = self.gate.get(action_id)
        self.assertEqual(action["status"], "pending")
        self.assertEqual(action["kind"], "outreach")
        self.assertFalse(self.gate.has_effect(action_id))
        self.assertTrue(self.binder.handles(action_id))
        self.assertEqual(self.calls, [])  # the yes alone ran nothing
        # Kevin's tap: the host approves, then dispatches to us.
        self.gate.approve(action_id)
        response = self.binder.dispatch_approved(action_id)
        self.assertEqual(response["status"], "done")
        self.assertEqual(self.calls[0][0], "outreach")
        self.assertEqual(self.gate.get(action_id)["status"], "executed")
        self.assertEqual(len(self.gate.executed_log), 1)
        # Consumed: the order is gone and cannot dispatch twice.
        self.assertFalse(self.binder.handles(action_id))
        self.assertIsNone(self.binder.dispatch_approved(action_id))
        self.assertEqual(len(self.calls), 1)

    def test_spoken_no_cancels_and_proposes_nothing(self):
        self.binder.handle("buy a new laptop")
        out = self.binder.handle("no")
        self.assertIn("Cancelled", out.speech)
        self.assertEqual(self.gate.pending(), [])
        self.assertEqual(self.binder._orders, {})

    def test_down_bridge_leaves_approval_and_order_for_retry(self):
        binder = VoiceBinder(self.brain, clock=FakeClock())  # no executor
        binder.handle("send an email to Nolan about the demo")
        out = binder.handle("yes")
        action_id = out.gate_action_id
        self.gate.approve(action_id)
        response = binder.dispatch_approved(action_id)
        self.assertEqual(response["status"], "down")
        # Approval NOT consumed by the no-run; order still registered.
        self.assertEqual(self.gate.get(action_id)["status"], "approved")
        self.assertTrue(binder.handles(action_id))
        # Once a host executor exists, the same approval completes.
        binder.bridge.pip_executor = lambda name, args: {"ran": name}
        response = binder.dispatch_approved(action_id)
        self.assertEqual(response["status"], "done")
        self.assertEqual(self.gate.get(action_id)["status"], "executed")

    def test_unknown_action_is_not_ours(self):
        self.assertIsNone(self.binder.dispatch_approved("j-nope"))
        self.assertFalse(self.binder.handles("j-nope"))


class TestNoHostGate(unittest.TestCase):
    """R2: no host gate reachable -> gated voice commands refuse,
    plainly; navigation still works; nothing is executed anywhere."""

    def setUp(self):
        self.binder = VoiceBinder(None, hud=RecordingHud(),
                                  clock=FakeClock())

    def test_gated_command_refuses_plainly(self):
        out = self.binder.handle("send an email to Nolan about the demo")
        self.assertEqual(out.route, "refused")
        self.assertIn("approval gate", out.speech)
        self.assertIn("Nothing was proposed", out.speech)
        self.assertIsNone(self.binder.gate)
        self.assertEqual(self.binder._orders, {})

    def test_navigation_still_works_without_a_host(self):
        out = self.binder.handle("open Brain")
        self.assertEqual(out.route, "fast-path")
        self.assertEqual(out.hud_commands,
                         [{"cmd": "open", "slice": "brain"}])

    def test_status_read_admits_the_gate_is_unreachable(self):
        out = self.binder.handle("what's waiting on me")
        self.assertIn("isn't reachable", out.speech)


class TestBrainDelegation(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.gate = Gate()
        self.book = ScheduleBook(tmp / "s.json")
        self.brain = Brain(
            memory=LocalFallbackMemory(tmp / "f.jsonl"), gate=self.gate,
            schedule_book=self.book, executor=lambda plan: "done")
        self.binder = VoiceBinder(self.brain, clock=FakeClock())

    def test_schedule_flows_through_the_brain(self):
        out = self.binder.handle(
            "remind me tomorrow at 9 am to call Nolan")
        self.assertEqual(out.route, "brain")
        self.assertTrue(out.awaiting_confirmation)
        out = self.binder.handle("yes")
        self.assertEqual(out.route, "brain")
        items = self.book._load()
        self.assertEqual(len(items), 1)
        self.assertIn("call Nolan", items[0]["title"])

    def test_memory_store_is_write_on_say_not_gated(self):
        out = self.binder.handle("remember that the demo is on Friday")
        self.assertEqual(out.route, "brain")
        self.assertIn("Remembered", out.speech)
        self.assertEqual(self.gate.pending(), [])

    def test_read_only_capability_delegates(self):
        out = self.binder.handle("search for the weather in London")
        self.assertEqual(out.route, "brain")
        self.assertEqual(self.gate.pending(), [])


class TestVoiceOverHttp(unittest.TestCase):
    """The binder wired into the host server (server.py): /voice
    drives the HUD by data, and Kevin's tap on /gate/approve
    dispatches a voice order through the bridge — the R2 wiring,
    exercised over the real HTTP surface."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        cls.gate = Gate()
        cls.calls = []
        brain = Brain(memory=LocalFallbackMemory(Path(tmp) / "f.jsonl"),
                      gate=cls.gate,
                      schedule_book=ScheduleBook(Path(tmp) / "s.json"),
                      executor=lambda plan: "done")
        binder = VoiceBinder(
            brain, pip_executor=lambda name, args:
            cls.calls.append(name) or {"ran": name})
        cls.server = serve(brain, cls.gate, "127.0.0.1", 0, binder=binder)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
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

    def test_voice_navigation_returns_hud_commands(self):
        out = self._req("POST", "/voice", {"text": "open Brain"})
        self.assertEqual(out["route"], "fast-path")
        self.assertEqual(out["hud_commands"],
                         [{"cmd": "open", "slice": "brain"}])
        self.assertEqual(self.gate.pending(), [])

    def test_voice_gated_flow_dispatches_on_the_tap(self):
        out = self._req("POST", "/voice",
                        {"text": "send an email to Nolan about the demo"})
        self.assertEqual(out["route"], "gated")
        self.assertTrue(out["awaiting_confirmation"])
        out = self._req("POST", "/voice", {"text": "yes"})
        action_id = out["gate_action_id"]
        self.assertIsNotNone(action_id)
        done = self._req("POST", "/gate/approve", {"id": action_id})
        self.assertEqual(done["dispatched"], action_id)
        self.assertEqual(done["bridge"]["status"], "done")
        self.assertEqual(self.calls, ["outreach"])
        self.assertEqual(self.gate.get(action_id)["status"], "executed")


if __name__ == "__main__":
    unittest.main()
