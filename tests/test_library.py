"""Library index tests (build round, 2026-12-01)."""
import tempfile
import unittest
from pathlib import Path

from jarvis.library import build_index, load_index, search


class TestLibrary(unittest.TestCase):
    def test_build_and_search(self):
        tmp = Path(tempfile.mkdtemp())
        docs = tmp / "docs"
        docs.mkdir()
        (docs / "hud-notes.md").write_text(
            "# HUD Notes\nThe pie has ten slices.\n", encoding="utf-8")
        (docs / "other.md").write_text(
            "# Other\nNothing about pies.\n", encoding="utf-8")
        out = tmp / "state" / "library" / "index.json"
        entries = build_index([docs], out)
        self.assertEqual(len(entries), 2)
        self.assertTrue(out.exists())
        loaded = load_index(out)
        hits = search(loaded, "hud slices")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["name"], "hud-notes.md")
        self.assertEqual(hits[0]["kind"], "spec")
        self.assertIn("HUD Notes", hits[0]["summary"])

    def test_missing_index_loads_empty(self):
        self.assertEqual(load_index(Path("/nonexistent/index.json")), [])


if __name__ == "__main__":
    unittest.main()
