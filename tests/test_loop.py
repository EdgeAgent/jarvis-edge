import tempfile
import unittest
from pathlib import Path

from jarvis.brain import Brain
from jarvis.config import JarvisConfig
from jarvis.ears import FakeEars
from jarvis.gate import Gate
from jarvis.loop import VoiceLoop
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.mouth import FakeMouth
from jarvis.scheduler import ScheduleBook


def make_loop(heard: str):
    tmp = tempfile.mkdtemp()
    brain = Brain(memory=LocalFallbackMemory(Path(tmp) / "f.jsonl"),
                  gate=Gate(),
                  schedule_book=ScheduleBook(Path(tmp) / "s.json"))
    ears = FakeEars(heard)
    mouth = FakeMouth()
    return VoiceLoop(ears, mouth, brain, JarvisConfig()), ears, mouth


class TestLoopStates(unittest.TestCase):
    def test_full_turn_transitions(self):
        loop, ears, mouth = make_loop("jarvis, what do you remember about squaresup")
        reply = loop.run_once("ignored.wav")
        self.assertIsNotNone(reply)
        history = loop.state_history
        for expected in ("listening", "transcribing", "thinking", "speaking"):
            self.assertIn(expected, history)
        self.assertLess(history.index("listening"), history.index("transcribing"))
        self.assertLess(history.index("transcribing"), history.index("thinking"))
        self.assertEqual(mouth.spoken[-1], reply.speech)

    def test_no_wake_word_no_answer(self):
        loop, _ears, mouth = make_loop("the tv is talking about squaresup again")
        reply = loop.run_once("ignored.wav")
        self.assertIsNone(reply)
        self.assertEqual(loop.state, "idle")
        self.assertEqual(mouth.spoken, [])

    def test_barge_in_stops_playback(self):
        loop, _ears, mouth = make_loop("jarvis, what do you remember about squaresup")
        loop.run_once("ignored.wav")
        self.assertEqual(loop.state, "speaking")
        self.assertTrue(loop.barge_in())
        self.assertEqual(loop.state, "listening")
        self.assertTrue(mouth.last_handle.stopped)
        self.assertFalse(loop.barge_in())  # not speaking anymore

    def test_core_frame_follows_state(self):
        loop, _ears, _mouth = make_loop("jarvis, hello")
        self.assertEqual(loop.core_frame().mode, "breathing")
        loop.run_once("ignored.wav")
        frame = loop.core_frame()
        self.assertEqual(frame.mode, "reactive_output")
        self.assertEqual(frame.level_source, "tts")

    def test_confirmation_lands_in_confirming_state(self):
        loop, _ears, _mouth = make_loop("x")
        loop.handle_text("remind me tomorrow at 9 am to call Nolan")
        self.assertEqual(loop.state, "confirming")
        loop.handle_text("yes")
        self.assertEqual(loop.state, "speaking")


if __name__ == "__main__":
    unittest.main()
