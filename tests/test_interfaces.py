import struct
import tempfile
import unittest
import wave
from pathlib import Path

from jarvis.ears import (BackendUnavailable, FakeEars, FasterWhisperEars,
                         ParakeetEars, Transcript, wav_peak_level)
from jarvis.mouth import FakeMouth, NullMouth, SystemTTSMouth


def _make_wav(path: Path, peak: int = 16000, frames: int = 8000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", peak if i % 2 else -peak)
                               for i in range(frames)))


class TestEarsContract(unittest.TestCase):
    def test_fake_ears_contract(self):
        ears = FakeEars("jarvis, hello")
        ok, _ = ears.available()
        self.assertTrue(ok)
        t = ears.transcribe("whatever.wav")
        self.assertIsInstance(t, Transcript)
        self.assertEqual(t.text, "jarvis, hello")
        self.assertEqual(t.backend, "fake")

    def test_parakeet_never_fakes(self):
        # When Parakeet's runtime/model is absent, transcribe must raise
        # BackendUnavailable rather than invent a transcript. When it IS
        # present (venv + model downloaded), a real transcript is fine.
        ears = ParakeetEars()
        ok, why = ears.available()
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "a.wav"
            _make_wav(wav)
            if not ok:
                self.assertTrue(why)
                with self.assertRaises(BackendUnavailable):
                    ears.transcribe(wav)
            else:
                t = ears.transcribe(wav)
                self.assertIsInstance(t.text, str)

    def test_faster_whisper_reports_availability(self):
        ears = FasterWhisperEars()
        ok, why = ears.available()
        self.assertIsInstance(ok, bool)
        if not ok:
            self.assertTrue(why)
            with self.assertRaises(BackendUnavailable):
                ears.transcribe("x.wav")

    def test_wav_peak_level(self):
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "a.wav"
            _make_wav(wav, peak=16384)
            self.assertAlmostEqual(wav_peak_level(wav), 0.5, places=2)


class TestMouthContract(unittest.TestCase):
    def test_fake_mouth_level_feed(self):
        mouth = FakeMouth(level=0.7)
        self.assertEqual(mouth.output_level(), 0.0)
        handle = mouth.speak_async("hello Kevin")
        self.assertEqual(mouth.spoken, ["hello Kevin"])
        self.assertAlmostEqual(mouth.output_level(), 0.7)
        handle.stop()  # barge-in path
        self.assertTrue(handle.done())
        self.assertEqual(mouth.output_level(), 0.0)

    def test_null_mouth_records(self):
        mouth = NullMouth()
        mouth.speak("spoken into the void")
        self.assertEqual(mouth.spoken, ["spoken into the void"])

    def test_system_mouth_honest_availability(self):
        mouth = SystemTTSMouth()
        ok, why = mouth.available()
        self.assertIsInstance(ok, bool)
        if not ok:
            self.assertIn("No system TTS", why)


if __name__ == "__main__":
    unittest.main()
