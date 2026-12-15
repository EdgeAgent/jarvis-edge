import tempfile
import unittest
from pathlib import Path

from jarvis.presence import CORE_MODES, PanelIntent, Presence


class TestCoreMapping(unittest.TestCase):
    def setUp(self):
        self.presence = Presence(started_at=1000.0)

    def test_every_loop_state_has_a_core_mode(self):
        for state in ("idle", "listening", "transcribing", "thinking",
                      "speaking", "confirming", "working", "error"):
            self.assertIn(state, CORE_MODES)

    def test_idle_breathes(self):
        frame = self.presence.frame("idle", now=1001.0)
        self.assertEqual(frame.mode, "breathing")
        self.assertTrue(0.3 <= frame.glow <= 0.65)
        self.assertEqual(frame.level_source, "none")

    def test_listening_reacts_to_mic_level(self):
        quiet = self.presence.frame("listening", mic_level=0.0, now=1001.0)
        loud = self.presence.frame("listening", mic_level=0.9, now=1001.0)
        self.assertEqual(quiet.mode, "reactive_input")
        self.assertEqual(quiet.level_source, "mic")
        self.assertGreater(loud.pulse, quiet.pulse)
        self.assertGreater(loud.glow, quiet.glow)
        self.assertAlmostEqual(loud.pulse, 0.9)

    def test_speaking_reacts_to_tts_level(self):
        frame = self.presence.frame("speaking", tts_level=0.6, now=1001.0)
        self.assertEqual(frame.mode, "reactive_output")
        self.assertEqual(frame.level_source, "tts")
        self.assertAlmostEqual(frame.pulse, 0.6)

    def test_working_has_own_motion(self):
        frame = self.presence.frame("thinking", now=1001.0)
        self.assertEqual(frame.mode, "working")
        self.assertEqual(frame.level_source, "internal")

    def test_levels_are_clamped(self):
        frame = self.presence.frame("listening", mic_level=7.5, now=1001.0)
        self.assertLessEqual(frame.pulse, 1.0)


class TestPanelIntent(unittest.TestCase):
    def test_known_kinds(self):
        intent = PanelIntent("approval", "Draft awaiting approval", {})
        self.assertEqual(intent.kind, "approval")

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            PanelIntent("hologram", "nope", {})


if __name__ == "__main__":
    unittest.main()
