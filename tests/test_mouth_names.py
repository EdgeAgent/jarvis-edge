"""Regression: Roboto must be able to say "Kevin" and "Jarvis".

Found by running the sherpa-onnx Kokoro route (2026-11-28): the
lexicon tokenizer silently SKIPS out-of-vocabulary words, and neither
name is in the stock multi-lang v1_1 lexicons — "Kevin." alone
synthesized to 0.26s of near-silence. The fix is the shipped custom
lexicon (``jarvis/data/lexicon-names.txt``), appended to the model's
lexicon list by ``KokoroMouth._lexicon_files``. These tests prove the
names survive all the way to the TTS layer: the entries exist, every
phone in them is a real token in the model's tokens.txt, the mouth
actually wires the file into the sherpa config, and — where the real
runtime + model are present — the synthesized audio for each name is
voiced speech, not the skipped-word stub.
"""

import struct
import unittest
import wave
from pathlib import Path

from jarvis.mouth import KokoroMouth, custom_lexicon_path

NAMES = ("kevin", "jarvis")


def _parse_lexicon(path):
    entries = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        word, _, phones = line.partition(" ")
        entries[word] = phones.split()
    return entries


def _model_dir():
    mouth = KokoroMouth()
    return mouth.sherpa_model_dir if mouth._sherpa_files() else None


class TestCustomLexicon(unittest.TestCase):
    def test_lexicon_file_shipped(self):
        path = custom_lexicon_path()
        self.assertIsNotNone(path, "jarvis/data/lexicon-names.txt missing")

    def test_names_have_entries(self):
        entries = _parse_lexicon(custom_lexicon_path())
        for name in NAMES:
            self.assertIn(name, entries)
            self.assertGreaterEqual(len(entries[name]), 4,
                                    f"{name} entry looks too short")

    def test_entry_phones_are_real_tokens(self):
        model = _model_dir()
        if model is None:
            self.skipTest("Kokoro model dir not present on this machine")
        tokens = set()
        for line in (model / "tokens.txt").read_text(
                encoding="utf-8").splitlines():
            parts = line.rsplit(" ", 1)
            if len(parts) == 2:
                tokens.add(parts[0])
        for word, phones in _parse_lexicon(custom_lexicon_path()).items():
            for phone in phones:
                self.assertIn(phone, tokens,
                              f"{word}: phone {phone!r} not in tokens.txt")

    def test_stock_lexicon_really_lacks_the_names(self):
        # Guards the premise: if a future model ships the names in its
        # stock lexicon, this test says the custom file may be retired.
        model = _model_dir()
        if model is None:
            self.skipTest("Kokoro model dir not present on this machine")
        stock = set()
        for lex in model.glob("lexicon-*.txt"):
            stock.update(_parse_lexicon(lex))
        for name in NAMES:
            self.assertNotIn(name, stock)


class TestWiring(unittest.TestCase):
    def test_mouth_appends_custom_lexicon(self):
        mouth = KokoroMouth()
        files = mouth._sherpa_files()
        if files is None:
            self.skipTest("Kokoro model dir not present on this machine")
        paths = mouth._lexicon_files(files)
        self.assertIn(str(custom_lexicon_path()), paths)
        # Stock files still there, custom file appended after them.
        for stock in files["lexicon"]:
            self.assertIn(str(stock), paths)
        self.assertEqual(paths[-1], str(custom_lexicon_path()))


class TestNamesSurviveSynthesis(unittest.TestCase):
    """End-to-end through the real sherpa route, when available."""

    def _synthesize(self, mouth, text):
        mouth._speak_sherpa(text)
        with wave.open(mouth.last_wav, "rb") as w:
            frames = w.readframes(w.getnframes())
            rate = w.getframerate()
            n = w.getnframes()
        samples = struct.unpack(f"<{len(frames) // 2}h", frames)
        peak = max((abs(s) for s in samples), default=0) / 32767.0
        return n / rate, peak

    def test_kevin_and_jarvis_are_spoken(self):
        mouth = KokoroMouth()
        ok, why = mouth.available()
        if not ok:
            self.skipTest(f"Kokoro unavailable: {why}")
        try:
            import sherpa_onnx  # noqa: F401
        except Exception:
            self.skipTest("sherpa-onnx route not installed")
        if mouth._sherpa_files() is None:
            self.skipTest("Kokoro model dir not present on this machine")
        for text in ("Kevin.", "Jarvis."):
            seconds, peak = self._synthesize(mouth, text)
            # The skipped-word baseline was 0.26s of near-silence for a
            # lone name; a spoken two-syllable name is ~0.5s of voiced
            # audio. Both bounds sit well clear of the failure mode.
            self.assertGreater(seconds, 0.4,
                               f"{text!r} too short ({seconds:.2f}s) — "
                               "the name was likely skipped again")
            self.assertGreater(peak, 0.05,
                               f"{text!r} peak {peak:.3f} — near-silence, "
                               "the name was likely skipped again")


if __name__ == "__main__":
    unittest.main()
