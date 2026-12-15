import unittest

from jarvis.audio_frontend import (OpenWakeWordDetector, SileroVad,
                                   SmartTurnDetector, TranscriptWakeWord)
from jarvis.ears import BackendUnavailable


class TestWakeWord(unittest.TestCase):
    def test_transcript_wake_word(self):
        det = TranscriptWakeWord("jarvis")
        self.assertTrue(det.detect_text("Jarvis, what do you know?"))
        self.assertFalse(det.detect_text("the tv mentioned a butler"))

    def test_openwakeword_honest_without_model(self):
        det = OpenWakeWordDetector(model_path="/nonexistent/jarvis.onnx")
        ok, why = det.available()
        self.assertFalse(ok)
        self.assertTrue(why)


class TestVad(unittest.TestCase):
    def test_silero_reports_honestly(self):
        vad = SileroVad(model_path="/nonexistent/silero_vad.onnx")
        ok, why = vad.available()
        self.assertFalse(ok)
        with self.assertRaises(BackendUnavailable):
            vad.has_speech("x.wav")


class TestSmartTurn(unittest.TestCase):
    def test_smart_turn_reports_honestly(self):
        det = SmartTurnDetector(model_path="/nonexistent/smart-turn.onnx")
        ok, why = det.available()
        self.assertFalse(ok)
        self.assertTrue(why)
        with self.assertRaises(BackendUnavailable):
            det.is_turn_complete("x.wav")


if __name__ == "__main__":
    unittest.main()
