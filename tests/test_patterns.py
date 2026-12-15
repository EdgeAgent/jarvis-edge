import tempfile
import unittest
from pathlib import Path

from jarvis.brain import Brain
from jarvis.gate import Gate
from jarvis.memory_adapter import LocalFallbackMemory
from jarvis.patterns import (MAX_CLARIFYING_QUESTIONS, OptionAssessment,
                             SourcedFact, build_check_report,
                             clarifying_questions, compare_options,
                             delegation_header, flag_outliers, frame_task,
                             make_briefing, needs_clarification,
                             parse_task_frame, reconcile_numbers,
                             render_briefing, render_checks, DelegatedTask)
from jarvis.scheduler import ScheduleBook


def make_brain(executor=None):
    tmp = tempfile.mkdtemp()
    return Brain(memory=LocalFallbackMemory(Path(tmp) / "facts.jsonl"),
                 gate=Gate(),
                 schedule_book=ScheduleBook(Path(tmp) / "sched.json"),
                 executor=executor)


class TestTaskFrame(unittest.TestCase):
    def test_render_shows_all_five_fields_and_marks_gaps(self):
        frame = frame_task("draft the launch post", format="document")
        rendered = frame.render()
        for label in ("Context:", "Specifics:", "Instruction:",
                      "Format:", "For:"):
            self.assertIn(label, rendered)
        self.assertIn("(unspecified)", rendered)
        self.assertEqual(frame.missing(), ["context", "specifics", "identify"])

    def test_frame_task_requires_an_instruction(self):
        with self.assertRaises(ValueError):
            frame_task("   ")

    def test_parse_extracts_format_identify_context_specifics(self):
        frame = parse_task_frame(
            'build the pricing sheet as a table for Kevin because the '
            'launch moved up, including "founding price" and taxes')
        self.assertEqual(frame.format, "table")
        self.assertEqual(frame.identify, "Kevin")
        self.assertIn("launch moved up", frame.context)
        self.assertIn("founding price", frame.specifics)
        self.assertIn("taxes", frame.specifics)

    def test_parse_never_invents_an_audience(self):
        frame = parse_task_frame("search for the latest news on the election")
        self.assertEqual(frame.identify, "")


class TestDelegationHeader(unittest.TestCase):
    def test_header_carries_goal_context_expectations(self):
        header = delegation_header("Launch the motel offer",
                                   "Gumroad listing is live",
                                   format="document", tone="plain")
        self.assertIn("Goal: Launch the motel offer", header)
        self.assertIn("Context: Gumroad listing is live", header)
        self.assertIn("format=document", header)
        self.assertIn("tone=plain", header)

    def test_absent_lines_are_omitted_not_faked(self):
        header = delegation_header("Just the goal")
        self.assertEqual(header, "Goal: Just the goal")

    def test_header_requires_a_goal(self):
        with self.assertRaises(ValueError):
            delegation_header("")

    def test_delegated_task_renders_same_header(self):
        task = DelegatedTask(goal="Ship it", context="Tests green")
        self.assertEqual(task.header(),
                         delegation_header("Ship it", "Tests green"))


class TestClarifyingQuestions(unittest.TestCase):
    def test_simple_tasks_never_trigger(self):
        for text in ("send an email to Nolan about the demo",
                     "search for the latest news on the election",
                     "look up who owns 388 Chalmers Street"):
            self.assertFalse(needs_clarification(parse_task_frame(text)), text)

    def test_vague_marker_triggers(self):
        frame = parse_task_frame("sort out the motel stuff")
        self.assertTrue(needs_clarification(frame))

    def test_multi_part_task_with_gaps_triggers(self):
        frame = parse_task_frame(
            "build the launch plan for the motel crew and the cleaning "
            "crew and the pest crew")
        self.assertTrue(needs_clarification(frame))

    def test_one_bounded_round_aimed_at_the_gaps(self):
        frame = parse_task_frame("sort out the motel stuff")
        questions = clarifying_questions(frame)
        self.assertGreaterEqual(len(questions), 1)
        self.assertLessEqual(len(questions), MAX_CLARIFYING_QUESTIONS)
        self.assertTrue(any("format" in q for q in questions))

    def test_fully_framed_vague_task_still_gets_one_question(self):
        frame = frame_task("deal with it", context="the inbox",
                           specifics=("unread mail",), format="list",
                           identify="Kevin")
        self.assertTrue(needs_clarification(frame))
        questions = clarifying_questions(frame)
        self.assertEqual(len(questions), 1)
        self.assertIn("scope", questions[0])


class TestBriefingSplit(unittest.TestCase):
    def test_facts_and_recommendations_render_labelled_and_separate(self):
        briefing = make_briefing(
            facts=[("Downloads are 214 total", "GitHub releases API")],
            recommendations=["Lead with the receptionist offer"])
        rendered = render_briefing(briefing)
        self.assertIn("A. Facts (sourced)", rendered)
        self.assertIn("source: GitHub releases API", rendered)
        self.assertIn("B. Recommendations", rendered)
        self.assertLess(rendered.index("A. Facts"),
                        rendered.index("B. Recommendations"))

    def test_fact_without_a_source_is_refused(self):
        with self.assertRaises(ValueError):
            SourcedFact("a claim", "")
        with self.assertRaises(ValueError):
            make_briefing(facts=[("a claim", "  ")])

    def test_empty_briefing_says_so(self):
        self.assertIn("Nothing to report", render_briefing(make_briefing()))


class TestDecisionLens(unittest.TestCase):
    OPTIONS = [
        OptionAssessment("Gumroad", cost="$0 upfront", risk="low",
                         effort="an hour", timeline="today",
                         dependencies="none"),
        OptionAssessment("Lemon Squeezy", cost="$0 upfront", risk="high",
                         effort="a day", timeline="blocked",
                         dependencies="identity check"),
    ]

    def test_table_covers_all_lenses_and_ends_in_one_recommendation(self):
        rendered = compare_options(self.OPTIONS, "Gumroad",
                                    "it can actually take the sale")
        for lens in ("Cost", "Risk", "Effort", "Timeline", "Dependencies"):
            self.assertIn(lens, rendered)
        self.assertEqual(rendered.count("Recommendation:"), 1)
        self.assertTrue(rendered.rstrip().endswith(
            "Recommendation: Gumroad — it can actually take the sale"))

    def test_recommendation_must_name_an_option(self):
        with self.assertRaises(ValueError):
            compare_options(self.OPTIONS, "Stripe")
        with self.assertRaises(ValueError):
            compare_options(self.OPTIONS[:1], "Gumroad")


class TestAnalystChecks(unittest.TestCase):
    def test_agreeing_sources_are_not_a_conflict(self):
        self.assertEqual(reconcile_numbers(
            {"downloads": {"github": 214, "mirror": 214}}), [])

    def test_conflicting_numbers_are_flagged_with_spread(self):
        conflicts = reconcile_numbers(
            {"downloads": {"github": 214, "old post": 145}})
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].spread, 69)

    def test_outlier_flag_carries_hypothesis_and_verification_step(self):
        flags = flag_outliers("price", {"a": 50, "b": 52, "c": 49,
                                        "d": 400})
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].source, "d")
        self.assertTrue(flags[0].hypothesis)
        self.assertIn("Re-pull price from d", flags[0].verification_step)

    def test_too_few_sources_no_flags(self):
        self.assertEqual(flag_outliers("price", {"a": 50, "b": 5000}), [])

    def test_render_checks_clean_and_dirty(self):
        clean = render_checks(build_check_report(
            {"downloads": {"github": 214, "mirror": 214}}))
        self.assertIn("no conflicts", clean)
        dirty = render_checks(build_check_report(
            {"downloads": {"github": 214, "old post": 145}},
            assumptions=["figures are all-time totals"]))
        self.assertIn("Conflicts to reconcile", dirty)
        self.assertIn("Assumptions:", dirty)


class TestBrainWiring(unittest.TestCase):
    def test_task_plan_carries_frame_and_header(self):
        brain = make_brain(executor=lambda plan: "results")
        reply = brain.handle("search for the latest news on the election")
        plan = reply.plan
        self.assertIsNotNone(plan)
        self.assertEqual(plan.frame.instruction,
                         "search for the latest news on the election")
        self.assertTrue(plan.header.startswith("Goal:"))
        self.assertEqual(plan.questions, [])
        self.assertTrue(plan.steps[0].startswith("Route to capability"))

    def test_ambiguous_task_gets_one_bounded_clarifying_round(self):
        brain = make_brain(executor=lambda plan: "done")
        reply = brain.handle("build something for the motel and the "
                             "cleaning crew and the pest crew")
        plan = reply.plan
        self.assertGreaterEqual(len(plan.questions), 1)
        self.assertLessEqual(len(plan.questions), MAX_CLARIFYING_QUESTIONS)
        self.assertIn("clarifying round", plan.steps[0])

    def test_gate_detail_carries_the_header(self):
        brain = make_brain(executor=lambda plan: "done")
        brain.handle("send an email to Nolan about the demo")
        brain.handle("yes")
        pending = brain.gate.pending()
        self.assertEqual(len(pending), 1)
        self.assertIn("Goal: send an email to Nolan about the demo",
                      pending[0]["detail"])

    def test_memory_answer_is_a_labelled_sourced_fact(self):
        brain = make_brain()
        brain.handle("remember that SquaresUp costs 79 dollars a month")
        reply = brain.handle("what do you know about SquaresUp?")
        self.assertIn("A. Facts (sourced)", reply.speech)
        self.assertIn("79 dollars", reply.speech)
        self.assertIn("Memory in a Box", reply.speech)
        self.assertNotIn("B. Recommendations", reply.speech)

    def test_brief_compare_and_check_numbers_surfaces(self):
        brain = make_brain()
        reply = brain.brief([("Sales are $0 so far", "the scoreboard")],
                            ["Push the motel offer first"])
        self.assertIn("B. Recommendations", reply.speech)
        with self.assertRaises(ValueError):
            brain.brief([("an unsourced claim", "")])
        reply = brain.compare(TestDecisionLens.OPTIONS, "gumroad")
        self.assertIn("Recommendation: Gumroad", reply.speech)
        reply = brain.check_numbers({"downloads": {"a": 214, "b": 145}})
        self.assertIn("Conflicts to reconcile", reply.speech)


if __name__ == "__main__":
    unittest.main()
