"""PROMPT PATTERNS — the working habits baked into the Brain.

Distilled from the "100 Copilot Tips" sheet Kevin shared 2026-11-30
(extraction: ~/workspace/your_files/copilot-tips-jarvis-extraction-
2026-11-30.md). The app-bound tips (Teams/Outlook/Excel mechanics)
don't transfer to Jarvis; the prompting and analyst habits do. Six
patterns, each a named, deterministic, testable helper — no LLM calls,
no scattered prompt strings:

1. **CSI + EIF frame** (tip #33) — every task is parsed into
   Context / Specifics / Instruction / Format / Identify, so what's
   missing is visible instead of silently guessed.
2. **Goal–Context–Expectations header** (tip #38) — every delegated
   task (a :class:`~jarvis.brain.TaskPlan`) carries its goal, context
   and expected output shape up front.
3. **Bounded clarifying questions** (tip #43) — one round, at most
   :data:`MAX_CLARIFYING_QUESTIONS`, and only when a deterministic
   predicate says the task is big or ambiguous. Simple tasks never
   trigger it; Jarvis never interrogates Kevin in a loop.
4. **Facts vs suggestions split** (tip #46) — briefings separate
   (A) sourced facts from (B) recommendations, labelled. A fact
   without a source is refused — the Brain's grounded-or-silent law
   applied to its own output shape.
5. **Decision-lens comparison** (tip #47) — options compared on
   cost / risk / effort / timeline / dependencies, ending in exactly
   ONE recommendation (Kevin's one-clear-side rule).
6. **Analyst checks** (tips #82–85) — before numbers are reported:
   reconcile conflicting figures across sources, list assumptions,
   flag outliers with a hypothesis and the exact verification step
   for each. Extends VERIFY BEFORE IT REACHES KEVIN into code.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Mapping, Sequence

MAX_CLARIFYING_QUESTIONS = 3

# ----------------------------------------------------------------------
# 1. CSI + EIF task frame
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class TaskFrame:
    """A task, framed: Context, Specifics, Instruction, Format,
    Identify (who it's for). Empty fields are gaps, not defaults —
    :meth:`missing` names them so nothing is silently guessed."""
    instruction: str
    context: str = ""
    specifics: tuple[str, ...] = ()
    format: str = ""
    identify: str = ""

    def missing(self) -> list[str]:
        out = []
        if not self.context:
            out.append("context")
        if not self.specifics:
            out.append("specifics")
        if not self.format:
            out.append("format")
        if not self.identify:
            out.append("identify")
        return out

    def render(self) -> str:
        def show(value: str) -> str:
            return value if value else "(unspecified)"
        specifics = "; ".join(self.specifics) if self.specifics else "(unspecified)"
        return "\n".join([
            f"Context: {show(self.context)}",
            f"Specifics: {specifics}",
            f"Instruction: {self.instruction}",
            f"Format: {show(self.format)}",
            f"For: {show(self.identify)}",
        ])


def frame_task(instruction: str, *, context: str = "",
               specifics: Sequence[str] = (), format: str = "",
               identify: str = "") -> TaskFrame:
    instruction = (instruction or "").strip()
    if not instruction:
        raise ValueError("A task frame needs an instruction.")
    return TaskFrame(instruction=instruction, context=context.strip(),
                     specifics=tuple(s.strip() for s in specifics if s.strip()),
                     format=format.strip(), identify=identify.strip())


_FORMAT_HINTS: tuple[tuple[str, str], ...] = (
    ("as a table", "table"),
    ("in a table", "table"),
    ("as a list", "list"),
    ("list of", "list"),
    ("as a document", "document"),
    ("as a report", "report"),
    ("as a summary", "summary"),
)


def parse_task_frame(text: str) -> TaskFrame:
    """Deterministically frame a spoken task. Extraction is
    inspectable keyword/regex work, in the house style of
    ``route_capability`` and ``parse_schedule_intent``: what it can't
    find stays empty (a named gap), never invented."""
    raw = (text or "").strip()
    low = f" {raw.lower()} "

    fmt = ""
    for hint, name in _FORMAT_HINTS:
        if hint in low:
            fmt = name
            break
    if not fmt and re.search(r"\bbrief\b", low):
        fmt = "brief summary"

    identify = ""
    m = re.search(r"\bfor (the [a-z]+|[A-Z][a-z]+(?: [A-Z][a-z]+)?)\b", raw)
    if m and m.group(1).lower() not in ("the latest", "the following",
                                        "the first", "the next"):
        identify = m.group(1)

    context = ""
    for marker in (" because ", " so that "):
        if marker in low:
            context = raw[low.index(marker) + len(marker):].strip()
            break

    specifics: list[str] = []
    specifics.extend(s.strip() for s in re.findall(r'"([^"]+)"', raw))
    m = re.search(r"(?:including|must include)\s+(.+)$", raw, re.IGNORECASE)
    if m:
        specifics.extend(part.strip(" .")
                         for part in re.split(r",| and ", m.group(1))
                         if part.strip(" ."))

    return TaskFrame(instruction=raw, context=context,
                     specifics=tuple(specifics), format=fmt,
                     identify=identify)


# ----------------------------------------------------------------------
# 2. Goal–Context–Expectations header for delegated tasks
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Expectations:
    format: str = ""
    tone: str = ""
    length: str = ""

    def describe(self) -> str:
        parts = [f"{name}={value}" for name, value in
                 (("format", self.format), ("tone", self.tone),
                  ("length", self.length)) if value]
        return "; ".join(parts)


@dataclass(frozen=True)
class DelegatedTask:
    goal: str
    context: str = ""
    expectations: Expectations = field(default_factory=Expectations)

    def header(self) -> str:
        return delegation_header(self.goal, self.context,
                                 format=self.expectations.format,
                                 tone=self.expectations.tone,
                                 length=self.expectations.length)


def delegation_header(goal: str, context: str = "", *, format: str = "",
                      tone: str = "", length: str = "") -> str:
    """The header every delegated task carries up front (tip #38):
    what it's for, the background, and the expected output shape.
    Only what's known is printed — an absent line is an honest gap."""
    goal = (goal or "").strip()
    if not goal:
        raise ValueError("A delegated task needs a goal.")
    lines = [f"Goal: {goal}"]
    if context.strip():
        lines.append(f"Context: {context.strip()}")
    described = Expectations(format.strip(), tone.strip(), length.strip()).describe()
    if described:
        lines.append(f"Expectations: {described}")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 3. Bounded clarifying questions — one round, max 3, big tasks only
# ----------------------------------------------------------------------

_VAGUE_MARKERS = ("something", "somehow", "stuff", "whatever",
                  "deal with", "sort out", "handle it", "figure out",
                  "and so on")


def needs_clarification(frame: TaskFrame) -> bool:
    """The predicate: True only for a big or ambiguous task.

    - a vague marker ("do something about…", "sort out…") — the task
      names no concrete deliverable;
    - a multi-part task (2+ "and"-joined parts) with the output
      format or the context still unspecified;
    - a long task (14+ words) with no output format given.

    Short, concrete, single-part tasks never trigger it."""
    low = frame.instruction.lower()
    if any(marker in low for marker in _VAGUE_MARKERS):
        return True
    missing = frame.missing()
    if low.count(" and ") >= 2 and ("format" in missing or "context" in missing):
        return True
    if len(low.split()) >= 14 and not frame.format:
        return True
    return False


def clarifying_questions(frame: TaskFrame) -> list[str]:
    """The one bounded round: at most MAX_CLARIFYING_QUESTIONS sharp
    questions, aimed at the frame's gaps, specifics first. Non-empty
    whenever :func:`needs_clarification` fired."""
    questions: list[str] = []
    if not frame.specifics:
        questions.append(
            "What exactly should the result include — any must-haves or limits?")
    if not frame.format:
        questions.append(
            "What format do you want it in — list, table, document, "
            "or a spoken summary?")
    if not frame.context:
        questions.append("What's the background — what is this for?")
    if not frame.identify:
        questions.append("Who is the result for?")
    if not questions:
        questions.append(
            "Can you pin down the scope — what should it cover, and "
            "what should it leave out?")
    return questions[:MAX_CLARIFYING_QUESTIONS]


# ----------------------------------------------------------------------
# 4. Facts vs suggestions split
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class SourcedFact:
    statement: str
    source: str

    def __post_init__(self):
        if not (self.source or "").strip():
            raise ValueError(
                "A fact needs a source — no source, no fact "
                "(grounded or silent).")


@dataclass
class Briefing:
    facts: list[SourcedFact] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)


def make_briefing(facts: Sequence[SourcedFact | tuple[str, str]] = (),
                  recommendations: Sequence[str] = ()) -> Briefing:
    coerced = [f if isinstance(f, SourcedFact) else SourcedFact(f[0], f[1])
               for f in facts]
    return Briefing(facts=coerced,
                    recommendations=[r for r in recommendations if r.strip()])


def render_briefing(briefing: Briefing) -> str:
    """(A) sourced facts, then (B) recommendations — labelled, never
    blended (tip #46). A section with nothing in it is omitted, not
    padded."""
    lines: list[str] = []
    if briefing.facts:
        lines.append("A. Facts (sourced)")
        lines.extend(f"- {f.statement} (source: {f.source})"
                     for f in briefing.facts)
    if briefing.recommendations:
        lines.append("B. Recommendations")
        lines.extend(f"- {r}" for r in briefing.recommendations)
    return "\n".join(lines) if lines else (
        "Nothing to report: no sourced facts, no recommendations.")


# ----------------------------------------------------------------------
# 5. Decision-lens comparison — one recommendation, never a hedge
# ----------------------------------------------------------------------

DECISION_LENSES = ("cost", "risk", "effort", "timeline", "dependencies")


@dataclass(frozen=True)
class OptionAssessment:
    name: str
    cost: str = ""
    risk: str = ""
    effort: str = ""
    timeline: str = ""
    dependencies: str = ""


def compare_options(options: Sequence[OptionAssessment], recommendation: str,
                    reason: str = "") -> str:
    """Render the comparison table (tip #47) ending in exactly one
    recommendation. The recommendation must name one of the options —
    a hedged or off-table verdict is refused."""
    if len(options) < 2:
        raise ValueError("A decision-lens comparison needs at least two options.")
    names = {o.name.lower(): o.name for o in options}
    pick = names.get((recommendation or "").strip().lower())
    if pick is None:
        raise ValueError(
            f"Recommendation must name one of the options: "
            f"{', '.join(names.values())}.")
    lines = ["| Option | Cost | Risk | Effort | Timeline | Dependencies |",
             "| --- | --- | --- | --- | --- | --- |"]
    for o in options:
        lines.append("| " + " | ".join(
            [o.name, o.cost, o.risk, o.effort, o.timeline, o.dependencies]) + " |")
    verdict = f"Recommendation: {pick}"
    if reason.strip():
        verdict += f" — {reason.strip()}"
    lines.append(verdict)
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 6. Analyst checks — reconcile, assumptions, outliers
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class NumberConflict:
    metric: str
    values: tuple[tuple[str, float], ...]   # (source, value), sorted by source
    spread: float                            # max - min


@dataclass(frozen=True)
class OutlierFlag:
    metric: str
    source: str
    value: float
    median: float
    hypothesis: str
    verification_step: str


@dataclass
class CheckReport:
    conflicts: list[NumberConflict] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    outliers: list[OutlierFlag] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.conflicts and not self.outliers


def reconcile_numbers(
        reported: Mapping[str, Mapping[str, float]]) -> list[NumberConflict]:
    """Same metric, different values from different sources = a
    conflict to reconcile BEFORE reporting (tip #82). Metrics whose
    sources agree are not conflicts."""
    conflicts = []
    for metric, by_source in reported.items():
        values = tuple(sorted(by_source.items()))
        distinct = {v for _, v in values}
        if len(values) > 1 and len(distinct) > 1:
            figures = [v for _, v in values]
            conflicts.append(NumberConflict(
                metric=metric, values=values,
                spread=max(figures) - min(figures)))
    return conflicts


def flag_outliers(metric: str, values_by_source: Mapping[str, float], *,
                  factor: float = 3.0,
                  hypothesis: str = "possible stale, mis-scoped, "
                                    "or mis-keyed figure",
                  verification_step: str = "") -> list[OutlierFlag]:
    """Flag figures sitting a ``factor`` away from the median of
    their peers (tips #84–85). Each flag carries a hypothesis and the
    exact verification step. Fewer than 3 sources = no median worth
    trusting, no flags."""
    if len(values_by_source) < 3:
        return []
    median = statistics.median(values_by_source.values())
    flags = []
    for source, value in sorted(values_by_source.items()):
        if value == median:
            continue
        if median and (value > median * factor or value < median / factor):
            flags.append(OutlierFlag(
                metric=metric, source=source, value=value, median=median,
                hypothesis=hypothesis,
                verification_step=verification_step or (
                    f"Re-pull {metric} from {source} and confirm its "
                    f"scope and date before reporting it.")))
    return flags


def build_check_report(
        reported: Mapping[str, Mapping[str, float]] | None = None,
        assumptions: Sequence[str] = (),
        outlier_factor: float = 3.0) -> CheckReport:
    reported = reported or {}
    outliers: list[OutlierFlag] = []
    for metric, by_source in reported.items():
        outliers.extend(flag_outliers(metric, by_source, factor=outlier_factor))
    return CheckReport(conflicts=reconcile_numbers(reported),
                       assumptions=[a for a in assumptions if a.strip()],
                       outliers=outliers)


def render_checks(report: CheckReport) -> str:
    """The checks section (tips #82–85): conflicts to reconcile,
    assumptions on the table, outliers with their verification steps."""
    lines: list[str] = []
    if report.conflicts:
        lines.append("Conflicts to reconcile before reporting:")
        for c in report.conflicts:
            figures = ", ".join(f"{s}={v:g}" for s, v in c.values)
            lines.append(f"- {c.metric}: {figures} (spread {c.spread:g})")
    if report.assumptions:
        lines.append("Assumptions:")
        lines.extend(f"- {a}" for a in report.assumptions)
    if report.outliers:
        lines.append("Outliers — verify before reporting:")
        for o in report.outliers:
            lines.append(
                f"- {o.metric} from {o.source} is {o.value:g} vs a "
                f"median of {o.median:g} — hypothesis: {o.hypothesis}. "
                f"Verify: {o.verification_step}")
    return "\n".join(lines) if lines else (
        "Checks: no conflicts, no outliers, no assumptions to flag.")
