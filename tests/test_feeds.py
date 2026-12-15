"""HUD feed tests (build round, 2026-12-01).

The data rule under test: real sources produce live feeds with a
last_updated stamp; missing sources produce an honest no_feed —
never invented numbers. The /hud/* HTTP transport carries the same
feeds and sits behind the same pairing check as every endpoint.
"""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from jarvis import feeds
from jarvis.brain import Brain
from jarvis.gate import Gate
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.scheduler import ScheduleBook
from jarvis.server import serve


def _sources(tmp: Path) -> dict:
    graph = tmp / "graph.json"
    graph.write_text(json.dumps({
        "last_synced": "2026-12-01T07:13:09-05:00",
        "nodes": [{"id": "a", "label": "A", "category": "person"},
                  {"id": "b", "label": "B", "category": "goal"}],
        "edges": [{"source": "a", "target": "b"}],
    }), encoding="utf-8")
    pipe = tmp / "runs"
    pipe.mkdir()
    (pipe / "run-1.log").write_text("ok", encoding="utf-8")
    conn = tmp / "connectors"
    (conn / "gmail").mkdir(parents=True)
    (conn / "github").mkdir()
    agent = tmp / "state"
    agent.mkdir()
    (agent / "schedule.json").write_text("[]", encoding="utf-8")
    return {"brain_graph": graph,
            "pipeline_dirs": {"sales": pipe},
            "connector_dirs": [conn],
            "agent_dirs": [agent]}


class TestFeeds(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.src = _sources(self.tmp)

    def test_system_is_live_and_describes_this_host(self):
        out = feeds.feed_system()
        self.assertEqual(out["status"], "live")
        self.assertIn("last_updated", out)
        self.assertIn("disk", out["data"])
        self.assertIn("this host", out["host_note"])

    def test_brain_counts_and_sync_stamp(self):
        out = feeds.feed_brain(self.src["brain_graph"])
        self.assertEqual(out["status"], "live")
        self.assertEqual(out["data"]["nodes"], 2)
        self.assertEqual(out["data"]["edges"], 1)
        self.assertEqual(out["last_updated"], "2026-12-01T07:13:09-05:00")

    def test_brain_missing_is_no_feed(self):
        out = feeds.feed_brain(self.tmp / "nope.json")
        self.assertEqual(out["status"], "no_feed")
        self.assertIsNone(out["data"])

    def test_pipelines_visitor_is_no_feed(self):
        out = feeds.feed_pipelines(self.src["pipeline_dirs"])
        self.assertEqual(out["status"], "live")
        self.assertTrue(out["data"]["visitor_status"].startswith("NO FEED"))

    def test_pipelines_missing_source_is_no_feed(self):
        out = feeds.feed_pipelines({"sales": self.tmp / "missing"})
        self.assertEqual(out["status"], "no_feed")

    def test_connections_inventory(self):
        out = feeds.feed_connections(self.src["connector_dirs"])
        self.assertEqual(out["status"], "live")
        self.assertEqual(out["data"]["count"], 2)
        self.assertIn("not a live API probe", out["data"]["check"])

    def test_unknown_slice_is_no_feed(self):
        out = feeds.one_feed("warp-drive", self.src)
        self.assertEqual(out["status"], "no_feed")


class TestFeedsFixRound(unittest.TestCase):
    """Panel fix round 2026-12-01 (G5/G6/G8/G9/G10) — feeds track."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_brain_feed_sends_the_edges(self):
        # G9: the dashboard cannot draw links the feed never sends.
        out = feeds.feed_brain(_sources(self.tmp)["brain_graph"])
        sample = out["data"]["edge_sample"]
        self.assertEqual(len(sample), 1)
        # fixture graph keys edges source/target; feed normalises.
        self.assertEqual(sample[0], {"from": "a", "to": "b"})
        self.assertFalse(out["data"]["edges_sampled"])

    def test_pipeline_stamp_and_health_come_from_the_source(self):
        # G8: an old source must read STALE with the SOURCE's stamp,
        # not LIVE with a fetch-time stamp.
        import os
        import time
        pipe = self.tmp / "runs"
        pipe.mkdir()
        log = pipe / "run-1.log"
        log.write_text("ok", encoding="utf-8")
        old = time.time() - 3 * 24 * 3600
        os.utime(log, (old, old))
        out = feeds.feed_pipelines({"sales": pipe})
        sales = out["data"]["pipelines"]["sales"]
        self.assertEqual(sales["health"], "STALE")
        self.assertEqual(out["last_updated"], sales["last_activity"])
        self.assertNotEqual(out["last_updated"], feeds._now())

    def test_sales_stages_derive_from_real_artifacts(self):
        # G10: scan/qualify/send/reply from the artifacts each stage
        # leaves; paid has no local source and says NO FEED.
        goal = self.tmp / "goal"
        (goal / "files").mkdir(parents=True)
        (goal / "hidden_files").mkdir()
        for rel in ("files/buyer-scan-2026-12-01.md",
                    "files/cleveland-sourcing-2026-11-30.md",
                    "files/pitch-log-2026-11-29.md",
                    "hidden_files/reply-watch-state.md"):
            (goal / rel).write_text("x", encoding="utf-8")
        out = feeds.feed_pipelines({"sales": goal})
        stages = {s["name"]: s
                  for s in out["data"]["pipelines"]["sales"]["stages"]}
        self.assertEqual([s for s in stages],
                         ["scan", "qualify", "send", "reply", "paid"])
        for name in ("scan", "qualify", "send", "reply"):
            self.assertEqual(stages[name]["state"], "LIVE", name)
            self.assertTrue(stages[name]["evidence"], name)
        self.assertEqual(stages["paid"]["state"], "NO FEED")
        self.assertEqual(out["data"]["pipelines"]["sales"]["health"],
                         "LIVE")

    def test_connections_platforms_carry_views_and_honest_states(self):
        # G5/G6: Gmail is MAIL (never a social); a platform with no
        # connector in the catalog reports NO FEED, not a chip that
        # implies presence; the count is an inventory count.
        out = feeds.feed_connections(_sources(self.tmp)["connector_dirs"])
        platforms = {p["name"]: p for p in out["data"]["platforms"]}
        self.assertEqual(platforms["Gmail"]["view"], "MAIL")
        self.assertEqual(platforms["Gmail"]["state"], "IN CATALOG")
        self.assertEqual(platforms["GitHub"]["view"], "DEV")
        self.assertEqual(platforms["LinkedIn"]["view"], "SOCIALS")
        self.assertEqual(platforms["X"]["state"], "NO FEED")
        self.assertEqual(platforms["Vapi"]["view"], "PHONE")
        self.assertIn("Calendar", platforms)
        self.assertIn("Drive", platforms)
        self.assertIn("AgentMail", platforms)
        self.assertIn("Cloudflare", platforms)

    def test_agents_feed_is_labelled_state_not_run_logs(self):
        # G8: the AGENTS feed shows Jarvis local state and says so.
        out = feeds.feed_agents(_sources(self.tmp)["agent_dirs"])
        self.assertIn("not run logs", out["data"]["note"])
        src = out["data"]["sources"]["state"]
        self.assertEqual(src["health"], "LIVE")
        self.assertEqual(out["last_updated"], src["last_activity"])


class TestHudHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        gate = Gate()
        brain = Brain(memory=LocalFallbackMemory(Path(tmp) / "f.jsonl"),
                      gate=gate,
                      schedule_book=ScheduleBook(Path(tmp) / "s.json"),
                      executor=lambda plan: "done")
        cls.server = serve(brain, gate, "127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def _get(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}") as resp:
            return resp.status, json.loads(resp.read())

    def test_hud_system_over_http(self):
        status, body = self._get("/hud/system")
        self.assertEqual(status, 200)
        self.assertEqual(body["slice"], "system")
        self.assertEqual(body["status"], "live")

    def test_hud_unknown_slice_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/hud/warp")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
