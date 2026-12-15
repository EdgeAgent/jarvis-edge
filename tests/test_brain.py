import tempfile
import unittest
from pathlib import Path

from jarvis.brain import Brain
from jarvis.gate import Gate, GateError
from jarvis.memory_adapter import LocalFallbackMemory, MemoryBoxAdapter
from jarvis.scheduler import ScheduleBook


def make_brain(executor=None, memory=None):
    tmp = tempfile.mkdtemp()
    return Brain(memory=memory or LocalFallbackMemory(Path(tmp) / "facts.jsonl"),
                 gate=Gate(),
                 schedule_book=ScheduleBook(Path(tmp) / "sched.json"),
                 executor=executor)


class TestMemoryGrounding(unittest.TestCase):
    def test_answers_from_memory(self):
        brain = make_brain()
        brain.handle("remember that SquaresUp costs 79 dollars a month")
        reply = brain.handle("what do you know about SquaresUp?")
        self.assertIn("79 dollars", reply.speech)

    def test_admits_unknown_never_invents(self):
        brain = make_brain()
        reply = brain.handle("what is the capital of France?")
        self.assertIn("don't have that in memory", reply.speech)

    def test_real_memorybox_packing_is_used(self):
        # Integration: the Brain must actually pack context from the
        # real Memory in a Box, not a stand-in.
        tmp = tempfile.mkdtemp()
        memory = MemoryBoxAdapter(Path(tmp) / "box")
        brain = make_brain(memory=memory)
        brain.handle("remember that the SquaresUp demo house is on Augusta Crescent")
        reply = brain.handle("what do you remember about the SquaresUp demo house?")
        self.assertIn("Augusta Crescent", reply.speech)


class TestRepeatBackAndGate(unittest.TestCase):
    def test_state_changing_task_repeats_back_then_gates(self):
        calls = []
        brain = make_brain(executor=lambda plan: calls.append(plan.title) or "done")
        reply = brain.handle("send an email to Nolan about the demo")
        self.assertTrue(reply.awaiting_confirmation)
        self.assertIn("I heard:", reply.speech)
        self.assertEqual(calls, [])               # nothing dispatched yet
        self.assertEqual(brain.gate.pending(), [])  # nothing proposed yet

        reply2 = brain.handle("yes")
        self.assertIsNotNone(reply2.gate_action_id)
        self.assertEqual(calls, [])               # still not executed
        pending = brain.gate.pending()
        self.assertEqual(len(pending), 1)
        with self.assertRaises(GateError):        # cannot execute unapproved
            brain.gate.execute(reply2.gate_action_id)
        brain.gate.approve(reply2.gate_action_id)
        brain.gate.execute(reply2.gate_action_id)
        self.assertEqual(calls, ["send an email to Nolan about the demo"])

    def test_no_cancels(self):
        brain = make_brain()
        brain.handle("send an email to Nolan about the demo")
        reply = brain.handle("no")
        self.assertIn("Cancelled", reply.speech)
        self.assertEqual(brain.gate.pending(), [])

    def test_research_is_not_gated(self):
        calls = []
        brain = make_brain(executor=lambda plan: calls.append(plan) or "results")
        reply = brain.handle("search for the latest news on the election")
        self.assertFalse(reply.awaiting_confirmation)
        self.assertEqual(len(calls), 1)
        self.assertIn(reply.plan.capability, ("web-search", "news-search"))
        self.assertEqual(brain.gate.pending(), [])

    def test_public_records_routing(self):
        calls = []
        brain = make_brain(executor=lambda plan: calls.append(plan) or "ok")
        brain.handle("look up who owns 388 Chalmers Street")
        self.assertEqual(calls[0].capability, "public-records")


class TestSchedulingFlow(unittest.TestCase):
    def test_one_off_books_after_voice_confirmation(self):
        brain = make_brain()
        reply = brain.handle("remind me tomorrow at 9 am to call Nolan")
        self.assertTrue(reply.awaiting_confirmation)
        self.assertIn("I heard:", reply.speech)
        reply2 = brain.handle("yes")
        self.assertIn("Booked", reply2.speech)
        self.assertEqual(len(brain.schedule_book.upcoming()), 1)

    def test_recurring_goes_to_gate_not_book(self):
        brain = make_brain()
        brain.handle("remind me every day at 7 am to check the board")
        reply = brain.handle("yes")
        self.assertIsNotNone(reply.gate_action_id)
        self.assertEqual(brain.schedule_book.upcoming(), [])  # not booked yet
        brain.gate.approve(reply.gate_action_id)
        brain.gate.execute(reply.gate_action_id)
        self.assertEqual(len(brain.schedule_book.upcoming()), 1)  # now booked

    def test_unparseable_schedule_asks_instead_of_guessing(self):
        brain = make_brain()
        reply = brain.handle("schedule something sometime")
        self.assertIn("couldn't pin down", reply.speech)


if __name__ == "__main__":
    unittest.main()
