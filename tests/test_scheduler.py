import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from jarvis.scheduler import ScheduleBook, parse_schedule_intent

NOW = datetime(2026, 11, 28, 10, 0)  # a Saturday


class TestParse(unittest.TestCase):
    def test_simple_reminder_tomorrow(self):
        intent = parse_schedule_intent(
            "remind me tomorrow at 9 am to call Nolan", now=NOW)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.when, datetime(2026, 11, 29, 9, 0))
        self.assertEqual(intent.kind, "reminder")
        self.assertIsNone(intent.recurrence)
        self.assertFalse(intent.needs_gate)
        self.assertIn("call Nolan", intent.title)

    def test_weekday_and_invitee_is_outward_facing(self):
        intent = parse_schedule_intent(
            "schedule a call with Nolan Evans on Tuesday at 2 pm", now=NOW)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.when, datetime(2026, 12, 1, 14, 0))
        self.assertEqual(intent.invitees, ["Nolan Evans"])
        self.assertTrue(intent.needs_gate)

    def test_recurrence_needs_gate(self):
        intent = parse_schedule_intent(
            "remind me every day at 7 am to check the board", now=NOW)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.recurrence, "daily")
        self.assertTrue(intent.needs_gate)

    def test_bare_time_rolls_to_tomorrow_when_past(self):
        intent = parse_schedule_intent("remind me at 9 am to stretch", now=NOW)
        self.assertEqual(intent.when, datetime(2026, 11, 29, 9, 0))

    def test_non_schedule_returns_none(self):
        self.assertIsNone(parse_schedule_intent("what's the weather like", now=NOW))

    def test_describe_is_speakable(self):
        intent = parse_schedule_intent(
            "remind me tomorrow at 9 am to call Nolan", now=NOW)
        self.assertIn("Sunday November 29 at 09:00 AM", intent.describe())


class TestBook(unittest.TestCase):
    def test_book_and_upcoming(self):
        with tempfile.TemporaryDirectory() as d:
            book = ScheduleBook(Path(d) / "s.json")
            intent = parse_schedule_intent(
                "remind me tomorrow at 9 am to call Nolan", now=NOW)
            record = book.book(intent)
            self.assertEqual(record["title"], intent.title)
            upcoming = book.upcoming(now=NOW)
            self.assertEqual(len(upcoming), 1)


if __name__ == "__main__":
    unittest.main()
