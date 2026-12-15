"""Command-center panel tests (2026-12-14, the de-slop build).

The panels behind presence-web (GET /panel/<name>, jarvis/panels.py)
must carry real local state or an honest empty state — never
fabricated content. These tests pin that: every builder against
real fixtures, the empty states against absent sources, the HTTP
surface end to end, and the shipped UI file itself against the
slop markers of the demo era.
"""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jarvis import panels  # noqa: E402
from jarvis.brain import Brain  # noqa: E402
from jarvis.config import JarvisConfig  # noqa: E402
from jarvis.gate import Gate  # noqa: E402
from jarvis.memory_adapter import LocalFallbackMemory  # noqa: E402
from jarvis.panels import EventLog  # noqa: E402
from jarvis.scheduler import ScheduleBook  # noqa: E402
from jarvis.server import presence_web_dir, serve  # noqa: E402
from jarvis.wallet import WalletConfig  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class _HomeCase(unittest.TestCase):
    """Isolates the app home (state/ lives under it) per test."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(
            os.environ, {"JARVIS_APP_HOME": self.tmp})
        self._env.start()
        self.addCleanup(self._env.stop)
        self.state = Path(self.tmp) / "state"
        self.state.mkdir(parents=True, exist_ok=True)


# ----------------------------------------------------------------------
# EventLog
# ----------------------------------------------------------------------
class TestEventLog(unittest.TestCase):
    def test_starts_with_the_start_event_only(self):
        log = EventLog()
        events = log.events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "system")
        self.assertIn("started", events[0]["text"])

    def test_records_in_order_and_bounds(self):
        log = EventLog(limit=5)
        for i in range(10):
            log.record("command", f"cmd {i}")
        texts = [e["text"] for e in log.events(limit=60)]
        self.assertEqual(len(log._events), 5)
        self.assertEqual(texts[-1], "cmd 9")


# ----------------------------------------------------------------------
# Feed
# ----------------------------------------------------------------------
class TestFeedPanel(unittest.TestCase):
    def test_feed_carries_events_and_gate_state(self):
        gate = Gate()
        action = gate.propose(kind="send", title="Send the thing")
        gate.approve(action["id"])
        gate.execute(action["id"])
        gate.propose(kind="send", title="Still waiting")
        log = EventLog()
        log.record("command", "Command: hello")
        out = panels.panel_feed(log, gate)
        self.assertEqual(out["status"], "live")
        kinds = [e["kind"] for e in out["events"]]
        self.assertIn("command", kinds)
        self.assertEqual([a["title"] for a in out["gate_pending"]],
                         ["Still waiting"])
        self.assertEqual([e["title"] for e in out["gate_executed"]],
                         ["Send the thing"])


# ----------------------------------------------------------------------
# Ideas / goals — state JSON lists, empty until written
# ----------------------------------------------------------------------
class TestIdeasGoalsPanels(_HomeCase):
    def test_empty_without_files(self):
        for builder in (panels.panel_ideas, panels.panel_goals):
            out = builder()
            self.assertEqual(out["status"], "empty")
            self.assertTrue(out["reason"])

    def test_ideas_from_file(self):
        (self.state / "ideas.json").write_text(json.dumps(
            [{"title": "Globe view", "note": "zoom by voice",
              "status": "concept"}]), encoding="utf-8")
        out = panels.panel_ideas()
        self.assertEqual(out["status"], "live")
        self.assertEqual(out["ideas"][0]["title"], "Globe view")

    def test_goals_progress_only_when_stated(self):
        (self.state / "goals.json").write_text(json.dumps([
            {"title": "Money in", "note": "first", "progress_pct": 130},
            {"title": "No number", "note": "unstated"},
        ]), encoding="utf-8")
        out = panels.panel_goals()
        self.assertEqual(out["goals"][0]["progress_pct"], 100)  # clamped
        self.assertNotIn("progress_pct", out["goals"][1])

    def test_bad_json_is_empty_not_a_crash(self):
        (self.state / "ideas.json").write_text("{nope", encoding="utf-8")
        self.assertEqual(panels.panel_ideas()["status"], "empty")


# ----------------------------------------------------------------------
# Artifacts — the library index
# ----------------------------------------------------------------------
class TestArtifactsPanel(_HomeCase):
    def test_empty_without_index(self):
        self.assertEqual(panels.panel_artifacts()["status"], "empty")

    def test_entries_from_index(self):
        lib = self.state / "library"
        lib.mkdir(parents=True)
        (lib / "index.json").write_text(json.dumps(
            [{"name": "spec.md", "kind": "spec",
              "path_or_url": "/x/spec.md", "summary": "A spec",
              "updated": "2026-12-14T00:00:00+00:00"}]),
            encoding="utf-8")
        out = panels.panel_artifacts()
        self.assertEqual(out["status"], "live")
        self.assertEqual(out["artifacts"][0]["name"], "spec.md")


# ----------------------------------------------------------------------
# God's Eye — the brain graph
# ----------------------------------------------------------------------
class TestGodsEyePanel(_HomeCase):
    def test_missing_graph_is_empty_with_reason(self):
        out = panels.panel_godseye(Path(self.tmp) / "nope.json")
        self.assertEqual(out["status"], "empty")
        self.assertIn("not found", out["reason"])

    def test_graph_counts_and_sample(self):
        graph = {"last_synced": "2026-12-14T00:00:00Z",
                 "nodes": [{"id": "a", "label": "A", "category": "x"},
                           {"id": "b", "label": "B", "category": "y"}],
                 "edges": [{"from": "a", "to": "b"}]}
        path = Path(self.tmp) / "graph.json"
        path.write_text(json.dumps(graph), encoding="utf-8")
        out = panels.panel_godseye(path)
        self.assertEqual(out["status"], "live")
        self.assertEqual(out["graph"]["nodes"], 2)
        self.assertEqual(out["graph"]["edges"], 1)


# ----------------------------------------------------------------------
# Wallet — real config + ledger
# ----------------------------------------------------------------------
class TestWalletPanel(_HomeCase):
    def _config(self) -> JarvisConfig:
        cfg = JarvisConfig()
        cfg.wallet = WalletConfig(
            ledger_path=str(Path(self.tmp) / "ledger.jsonl"))
        return cfg

    def test_unconfigured_wallet_is_live_but_plain(self):
        out = panels.panel_wallet(self._config())
        self.assertEqual(out["status"], "live")
        self.assertIn("not configured", out["wallet"]["crypto"])
        self.assertEqual(out["wallet"]["crypto_address"], "")
        self.assertEqual(out["ledger"], [])
        self.assertEqual(out["spent_today_cents"], 0)

    def test_ledger_entries_come_from_the_real_ledger(self):
        from jarvis.wallet import build_wallet
        cfg = self._config()
        wallet = build_wallet(cfg)
        wallet.spend(500, "test spend under threshold")
        out = panels.panel_wallet(cfg)
        self.assertEqual(len(out["ledger"]), 1)
        self.assertEqual(out["ledger"][0]["purpose"],
                         "test spend under threshold")
        self.assertEqual(out["spent_today_cents"], 500)


# ----------------------------------------------------------------------
# Systems
# ----------------------------------------------------------------------
class TestSystemsPanel(_HomeCase):
    def test_systems_reports_real_wiring(self):
        brain = Brain(
            memory=LocalFallbackMemory(Path(self.tmp) / "f.jsonl"),
            gate=Gate(),
            schedule_book=ScheduleBook(Path(self.tmp) / "s.json"))
        out = panels.panel_systems(brain, brain.gate, EventLog(),
                                   JarvisConfig())
        self.assertEqual(out["status"], "live")
        self.assertIn("platform", out["diagnostics"])
        self.assertFalse(out["brain"]["llm"]["wired"])
        self.assertEqual(out["brain"]["memory_facts"], 0)
        self.assertEqual(out["gate_pending"], 0)
        self.assertGreaterEqual(out["server_uptime_seconds"], 0)


# ----------------------------------------------------------------------
# HTTP surface: UI at /, panels, feed follows real commands
# ----------------------------------------------------------------------
class TestPanelHttp(_HomeCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.mkdtemp()
        gate = Gate()
        brain = Brain(
            memory=LocalFallbackMemory(Path(cls._tmp) / "f.jsonl"),
            gate=gate,
            schedule_book=ScheduleBook(Path(cls._tmp) / "s.json"),
            executor=lambda plan: "done")
        cfg = JarvisConfig()
        cfg.wallet = WalletConfig(
            ledger_path=str(Path(cls._tmp) / "ledger.jsonl"))
        cls.server = serve(brain, gate, "127.0.0.1", 0, config=cfg)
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
            f"http://127.0.0.1:{self.port}{path}", data=data,
            method=method, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode()

    def test_ui_served_at_root(self):
        status, body = self._req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Jarvis — Command Center", body)
        self.assertIn("/panel/", body)

    def test_all_panels_answer(self):
        for name in panels.PANELS:
            status, body = self._req("GET", f"/panel/{name}")
            self.assertEqual(status, 200, name)
            out = json.loads(body)
            self.assertEqual(out["panel"], name)
            self.assertIn(out["status"], ("live", "empty"))

    def test_unknown_panel_404s(self):
        status, _ = self._req("GET", "/panel/nope")
        self.assertEqual(status, 404)

    def test_vendored_anime_served(self):
        status, body = self._req("GET", "/vendor/anime.min.js")
        self.assertEqual(status, 200)
        self.assertIn("anime.js v3.2.2", body[:200])

    def test_vendor_route_is_an_exact_whitelist(self):
        for path in ("/vendor/other.js", "/vendor/../index.html",
                     "/vendor/anime.min.js/extra", "/index.html/../x"):
            status, _ = self._req("GET", path)
            self.assertEqual(status, 404, path)

    def test_feed_follows_real_commands(self):
        self._req("POST", "/say",
                  {"text": "remember that the panel test is live"})
        status, body = self._req("GET", "/panel/feed")
        out = json.loads(body)
        texts = [e["text"] for e in out["events"]]
        self.assertTrue(any("panel test is live" in t for t in texts),
                        texts)

    def test_presence_web_dir_is_the_repo_folder(self):
        self.assertEqual(presence_web_dir(), ROOT / "presence-web")
        self.assertTrue((presence_web_dir() / "index.html").exists())


# ----------------------------------------------------------------------
# The shipped UI carries no demo-era slop
# ----------------------------------------------------------------------
class TestUiHasNoSlop(unittest.TestCase):
    html = (ROOT / "presence-web" / "index.html").read_text(
        encoding="utf-8")

    def test_no_external_requests(self):
        # The guard's intent is "no EXTERNAL scripts": the one script
        # the UI loads is the vendored anime.js, served by the local
        # server from presence-web/vendor/ — never a CDN.
        self.assertNotIn("<script src=\"http", self.html)
        self.assertNotIn("<script src='http", self.html)
        self.assertNotIn("<script src=\"//", self.html)
        self.assertNotIn("<script src='//", self.html)
        self.assertIn("<script src=\"vendor/anime.min.js\"", self.html)
        self.assertEqual(self.html.count("<script src="), 1)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("cdnjs", self.html)
        self.assertNotIn("jsdelivr", self.html)

    def test_vendored_anime_is_local_and_licensed(self):
        vendor = ROOT / "presence-web" / "vendor"
        lib = vendor / "anime.min.js"
        self.assertTrue(lib.exists())
        head = lib.read_text(encoding="utf-8")[:200]
        self.assertIn("anime.js v3.2.2", head)
        self.assertIn("MIT", head)
        license_text = (vendor / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        self.assertIn("Julian Garnier", license_text)

    def test_no_fabricated_content_markers(self):
        for marker in ("fakeLevel", "answers = {", "Sweep complete",
                       "demo entries", "Demo values", "DEMO ·",
                       "simulated in this page", "Simulated brain",
                       "Springfield — awaiting", "Lehigh — assignment"):
            self.assertNotIn(marker, self.html, marker)

    def test_panels_come_from_the_local_api(self):
        for name in panels.PANELS:
            self.assertIn(f'data-tab="{name}"', self.html)
        self.assertIn('api("/panel/" + name)', self.html)
        self.assertIn('postJSON("/say"', self.html)


if __name__ == "__main__":
    unittest.main()
