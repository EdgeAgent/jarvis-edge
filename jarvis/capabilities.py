"""CAPABILITIES — the ability inventory Jarvis routes to.

DESIGN LAW — FULL PIP PARITY: Jarvis is a voice front-end to
EVERYTHING Pip does. If Pip can do it in chat, Jarvis's job is to do
it from speech. This registry is that inventory, named — not roadmap
vague. Each capability declares:

- ``executor``: ``local`` (implemented in this package), or
  ``pip-bridge`` (executed by Pip's own stack on the host — Jarvis
  plans the work order, Pip's tools run it; same tools, same data).
- ``state_changing``: True when the capability changes state outside
  the conversation. Those route through the approval gate, always.
  The default is True (fail-closed, panel fix 2026-12-01): a new
  capability is gated unless it is explicitly classified read-only.
- ``gate_rationale``: required on every registration — the recorded
  reason for the ``state_changing`` classification, either way.

Research reach is first-class here (Kevin, 2026-11-28): live web
search, news and world-politics search, public-records lookups, and
web scraping are named capabilities, not a generic "search" bullet.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Capability:
    name: str
    description: str
    executor: str                 # "local" | "pip-bridge"
    # Fail-closed: a capability is gated unless explicitly classified
    # read-only below, with the reason recorded in gate_rationale.
    state_changing: bool = True
    triggers: tuple[str, ...] = field(default_factory=tuple)
    gate_rationale: str = ""

    def __post_init__(self):
        if not self.gate_rationale.strip():
            raise ValueError(
                f"capability {self.name!r} has no gate_rationale: every "
                "registration must record why it is or is not gated")


CAPABILITIES: tuple[Capability, ...] = (
    # -- memory & conversation (local) ---------------------------------
    Capability("memory-recall",
               "Answer from Memory in a Box; admit when it doesn't know.",
               "local", False,
               ("remember", "what do you know", "recall"),
               gate_rationale="Read-only: answers from the local memory "
               "store; writes nothing, sends nothing, changes no state "
               "outside the conversation."),
    Capability("memory-store",
               "Store a fact Kevin states, with its source, into memory.",
               "local", False,
               ("remember that", "note that", "don't forget"),
               gate_rationale="Ungated BY DESIGN under the write-on-say "
               "rule (research report, 2026-12-01): a fact Kevin states "
               "must be written to Jarvis's local memory store in the "
               "same turn — gating the write would break write-on-say "
               "and lose the fact. The write is local-only, append-style "
               "and correctable (corrections append; nothing is sent or "
               "changed outside this machine), so it carries no "
               "external consequence to gate."),
    # -- scheduling (local core, gate for recurring/outward) -----------
    Capability("schedule",
               "Book a calendar event, reminder, or recurring job "
               "straight from speech — parsed, confirmed back by voice, "
               "booked. No forms, no typing.",
               "local", True,
               ("schedule", "remind me", "book", "every day", "every week"),
               gate_rationale="Gated: books events, reminders and "
               "recurring jobs — state created on Kevin's behalf, and "
               "recurring/outward items act after the conversation ends."),
    # -- research reach (Pip's full stack, voice-driven) ---------------
    Capability("web-search",
               "Live web search on anything.",
               "pip-bridge", False,
               ("search for", "look up", "google", "find out"),
               gate_rationale="Read-only retrieval: queries a search "
               "service and returns results; writes nothing and sends "
               "nothing on Kevin's behalf."),
    Capability("news-search",
               "Live news and world-politics search — what's happening, "
               "who said what, as of now.",
               "pip-bridge", False,
               ("news", "headline", "politics", "election", "war", "latest on"),
               gate_rationale="Read-only retrieval: fetches current news "
               "and returns it; no write, send, or external state change."),
    Capability("public-records",
               "Public-records lookups — property/assessor records, "
               "corporate filings, court and registry records.",
               "pip-bridge", False,
               ("public record", "assessor", "who owns", "filing", "registry"),
               gate_rationale="Read-only lookup of public records; "
               "queries and returns, never files, writes, or submits."),
    Capability("web-scrape",
               "Scrape pages/sites into structured data Kevin can use.",
               "pip-bridge", False,
               ("scrape", "pull from that site", "extract"),
               gate_rationale="Read-only extraction: fetches pages and "
               "returns structured data to the conversation; it does not "
               "post, submit forms, or change the source."),
    # -- doing the work (Pip's stack) ----------------------------------
    Capability("build",
               "Build software, documents, pages, media — the full "
               "build stack, carried to the gate.",
               "pip-bridge", True,
               ("build", "make me", "create", "write me"),
               gate_rationale="Gated: creates and modifies real "
               "artefacts (code, documents, pages, media) on disk and in "
               "Kevin's systems — state change outside the conversation."),
    Capability("run-systems",
               "Run Kevin's systems and standing programmes (channels, "
               "pipelines, dashboards) and report real status.",
               "pip-bridge", True,
               ("run", "check on", "status of", "post"),
               gate_rationale="Gated: runs Kevin's standing systems and "
               "programmes, which can post, send and change live state "
               "while they run."),
    Capability("outreach",
               "Draft and — after the gate — send outreach: email, "
               "messages, posts. Drafting is free; sending is gated.",
               "pip-bridge", True,
               ("send", "email", "message", "pitch", "post"),
               gate_rationale="Gated: the send half is an external, "
               "hard-to-unsend action to third parties. (Drafting alone "
               "is free; the capability as routed includes sending.)"),
    Capability("commerce",
               "Buying, selling, payments. Always gated, always "
               "confirmed back first.",
               "pip-bridge", True,
               ("buy", "order", "pay", "sell"),
               gate_rationale="Gated: moves money — buying, selling and "
               "payments are irreversible external actions, always "
               "confirmed back first."),
)


def route_capability(text: str) -> Capability | None:
    """Keyword routing: the first capability whose triggers appear in
    the utterance. Deterministic and inspectable — the LLM-grade router
    on the host can override, never silently."""
    low = f" {text.lower()} "
    best: Capability | None = None
    best_len = 0
    for cap in CAPABILITIES:
        for trig in cap.triggers:
            if trig in low and len(trig) > best_len:
                best, best_len = cap, len(trig)
    return best


def inventory() -> list[dict]:
    return [{"name": c.name, "description": c.description,
             "executor": c.executor, "state_changing": c.state_changing,
             "gate_rationale": c.gate_rationale}
            for c in CAPABILITIES]
