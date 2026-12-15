"""VOICE BINDING — spoken commands wired to the HUD and the gate.

Voice-binding round, 2026-12-01 (the fix-round panel's verdict was
YES with two wiring conditions — this module is built to both):

- **R2 — the host gate or nothing.** A voice command that changes
  state routes through the HOST process's approval gate: the Gate
  instance owned by the Brain/server this binder is constructed
  around. The binder NEVER constructs a Gate of its own — a fresh
  per-invocation Gate (the standalone CLI's known limit) holds no
  approvals and could only ever refuse. When no host gate is
  reachable, gated voice commands refuse, plainly, and nothing is
  proposed or executed anywhere.
- **The fast path never touches the gate.** The recurring commands
  (HUD navigation, core state, status reads — the research report's
  top-commands list, jarvis-others-research-2026-12-01.md §5/§6)
  match a deterministic table and fire directly: no Brain planning,
  no bridge, no gate reads or writes beyond the read-only pending
  list Kevin asked to hear. Target: first response under 800 ms,
  hard ceiling ~2 s (the table is pure string matching over local
  state, so the budget is met by construction, and every result
  carries its measured ``elapsed_ms``).

Routing, in order:
1. A pending binder repeat-back consumes a yes/no verdict first.
2. The fast-path table (below).
3. A yes/no for a repeat-back the BRAIN is holding is forwarded to
   the Brain (its verdict handling is the one implementation).
4. A state-changing pip-bridge capability (build / run-systems /
   outreach / commerce) enters the binder's gated flow: repeat-back
   → Kevin's spoken yes → a proposal at the HOST gate (no effect
   attached) → Kevin's tap → the host hands the approved action to
   :meth:`VoiceBinder.dispatch_approved` → the Bridge — built on
   the SAME host gate — consumes the approval exactly once and
   executes with read-back verification. No fast path around the
   gate, no exceptions.
5. Everything else delegates to the Brain: conversation, memory
   (write-on-say is ungated by design), read-only capabilities, and
   scheduling — the scheduler's own gate rules live in the Brain
   (one-off personal items book after the spoken yes; recurring or
   outward-facing items are proposed at the same host gate).

HUD driving is data: the binder emits command dicts —
``{"cmd": "open", "slice": ...}``, ``{"cmd": "dashboard", ...}``,
``{"cmd": "home"}``, ``{"cmd": "setCore", "state": ...}`` — which
the host returns to the client and the client applies through
``window.JARVIS_HUD`` (hud.js: open / dashboard / home / setCore —
the same anime.js swell a tap drives). A host may also push them
through a :class:`HudDriver` as they are issued. Core state during
ordinary turns stays with the loop's presence layer (presence.py);
the binder emits setCore only when the command IS about the core
(stop talking / sleep / wake).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .brain import Brain, BrainReply, _NO, _YES
from .bridge import Bridge
from .capabilities import route_capability
from .gate import Gate

# -- the HUD surface, mirrored from hud.js SLICES --------------------
# id -> (spoken aliases, subsections). The HUD page is the source of
# truth for what exists; this table is the voice side of the same
# list and is pinned to it by test.
SLICES: dict[str, dict] = {
    "system": {"aliases": ("system", "diagnostics"),
               "subs": ("CPU", "MEMORY", "GPU", "DISK", "SCHEDULE")},
    "skills": {"aliases": ("skills", "skill"),
               "subs": ("LIBRARY", "BENCHMARK GATE", "LAST BUILT")},
    "brain": {"aliases": ("brain", "the brain", "memory"),
              "subs": ("GRAPH", "PEOPLE", "GROUPS", "RULES")},
    "pipelines": {"aliases": ("pipelines", "pipeline"),
                  "subs": ("SALES", "AUTOMATION", "CONTENT", "DEALS",
                           "SQUARESUP")},
    "goals": {"aliases": ("goals", "goal"),
              "subs": ("FINANCE $10K", "CAREER", "TRACKED ITEMS")},
    "connections": {"aliases": ("connections", "connection", "connectors"),
                    "subs": ("SOCIALS", "MAIL", "PHONE", "DEV", "WORKSPACE")},
    "agents": {"aliases": ("agents", "agent"),
               "subs": ("SCOUT", "PITCH", "BRAIN SYNC", "SWARM",
                        "HEARTBEAT", "THE PANEL")},
    "deliverables": {"aliases": ("deliverables",),
                     "subs": ("SHIPPED", "WAITING ON KEVIN")},
    "soul": {"aliases": ("soul",),
             "subs": ("IDENTITY", "VOICE", "STANDING RULES")},
    "vault": {"aliases": ("vault", "api vault"),
              "subs": ("LOGINS", "API KEYS", "PERMISSIONS")},
}

# Longest alias first, so "api vault" wins over "vault" and
# "the brain" over "brain" when both could prefix-match.
_ALIASES: list[tuple[str, str]] = sorted(
    ((alias, slice_id) for slice_id, spec in SLICES.items()
     for alias in spec["aliases"]),
    key=lambda pair: -len(pair[0]))

_OPEN_RE = re.compile(
    r"^(?:open|show|bring up|pull up|go to)\s+(?:me\s+)?(?:the\s+)?(.+)$")
_WAKE_PREFIX_RE = re.compile(r"^(?:hey\s+)?(?:jarvis|robot)[,:\s]+",
                             re.IGNORECASE)

_HOME_WORDS = {"go home", "home", "back", "back to the pie",
               "close", "close that", "close it", "fold back"}
_STOP_TALKING = {"stop talking", "be quiet", "quiet", "shut up"}
_STOP_ALL = {"stop everything", "stop all", "kill everything",
             "stop everything now"}
_SLEEP = {"go to sleep", "sleep", "nap time", "go to sleep jarvis"}
_WAKE = {"wake up", "wake", "i'm back", "im back"}
_REPEAT = {"say that again", "repeat that", "repeat", "what did you say"}
_WAITING = {"what's waiting on me", "what is waiting on me",
            "what's waiting", "what is waiting", "what needs my approval",
            "anything waiting", "what's pending", "what is pending"}
_RUNNING = {"what's running", "what is running", "what's booked",
            "what is booked", "what's on my schedule",
            "what is on my schedule", "what's coming up",
            "what is coming up"}

GATED_VOICE_REFUSAL = (
    "I can't run that by voice from here: the approval gate that "
    "holds your approvals isn't reachable in this process, and "
    "state-changing work never runs without it. Nothing was "
    "proposed, sent, or changed.")


@dataclass
class VoiceResult:
    speech: str
    route: str  # fast-path | brain | gated | refused
    hud_commands: list[dict] = field(default_factory=list)
    gate_action_id: str | None = None
    awaiting_confirmation: bool = False
    elapsed_ms: float = 0.0
    brain_reply: BrainReply | None = None
    control: dict = field(default_factory=dict)


class HudDriver:
    """Where HUD commands go when a host pushes them live (the HUD
    page's ``window.JARVIS_HUD`` surface, over whatever transport the
    host owns). The binder also returns every command on the result,
    so a request/response host needs no driver at all."""

    def apply(self, command: dict) -> None:
        raise NotImplementedError


class RecordingHud(HudDriver):
    """Test/host driver: records every command it is handed."""

    def __init__(self):
        self.commands: list[dict] = []

    def apply(self, command: dict) -> None:
        self.commands.append(dict(command))


def _norm(text: str) -> str:
    return " ".join(text.lower().strip().strip(" .!").split())


def _match_sub(slice_id: str, words: str) -> str | None:
    words = words.strip()
    if not words:
        return None
    for sub in SLICES[slice_id]["subs"]:
        low = sub.lower()
        if words == low or low.startswith(words) or words in low:
            return sub
    return None


def _match_open(rest: str) -> tuple[str, str | None] | None:
    """Parse the words after open/show into (slice_id, sub|None)."""
    rest = rest.strip()
    # "<sub> in <slice>" form: "mail in connections".
    if " in " in rest:
        left, right = rest.rsplit(" in ", 1)
        for alias, slice_id in _ALIASES:
            if right.strip() == alias:
                sub = _match_sub(slice_id, left)
                if sub:
                    return slice_id, sub
    for alias, slice_id in _ALIASES:
        if rest == alias:
            return slice_id, None
        if rest.startswith(alias + " "):
            sub = _match_sub(slice_id, rest[len(alias) + 1:])
            # A named slice with unrecognised trailing words still
            # opens the slice — the panel shows its subsections.
            return slice_id, sub
    return None


class VoiceBinder:
    """Binds utterances to the HUD, the fast path, and the host gate.

    Construct around the HOST process's Brain (``jarvis serve`` /
    the RO host): the binder takes its gate from ``brain.gate`` and
    builds its Bridge on that same instance. It never constructs a
    Gate. With no Brain (no host), navigation and core commands
    still work; gated commands refuse plainly (R2).
    """

    def __init__(self, brain: Brain | None = None, *,
                 hud: HudDriver | None = None,
                 bridge: Bridge | None = None,
                 pip_executor=None, clock=None):
        self.brain = brain
        self.hud = hud
        if bridge is not None and brain is not None \
                and bridge.gate is not None \
                and bridge.gate is not brain.gate:
            raise ValueError(
                "voice binder bridge is wired to a different gate "
                "than the host Brain's — voice approvals must live "
                "in the one host gate (panel R2)")
        self.gate: Gate | None = (
            brain.gate if brain is not None
            else bridge.gate if bridge is not None else None)
        if bridge is not None:
            self.bridge = bridge
        elif brain is not None:
            self.bridge = Bridge(memory=brain.memory,
                                 schedule_book=brain.schedule_book,
                                 gate=brain.gate,
                                 pip_executor=pip_executor)
        else:
            self.bridge = None
        self._clock = clock or time.monotonic
        self._pending: dict | None = None  # gated repeat-back slot
        self._orders: dict[str, dict] = {}  # gate action id -> order
        self._last_speech = ""

    # ------------------------------------------------------------------
    def handle(self, text: str) -> VoiceResult:
        start = self._clock()
        result = self._route(text or "")
        result.elapsed_ms = (self._clock() - start) * 1000.0
        if result.speech:
            self._last_speech = result.speech
        if self.hud is not None:
            for command in result.hud_commands:
                self.hud.apply(command)
        return result

    # ------------------------------------------------------------------
    def _route(self, text: str) -> VoiceResult:
        raw = text.strip()
        if not raw:
            return VoiceResult("I didn't catch that.", "fast-path")
        stripped = _WAKE_PREFIX_RE.sub("", raw, count=1)
        norm = _norm(stripped)

        # 1. Our own repeat-back slot consumes a verdict first.
        if self._pending is not None:
            verdict = self._verdict(norm)
            if verdict is True:
                return self._confirm_pending()
            if verdict is False:
                self._pending = None
                return VoiceResult("Cancelled. Nothing done.", "gated")
            self._pending = None  # stale: Kevin changed the subject

        # 2. The fast path: deterministic, no gate, no planning.
        fast = self._fast_path(norm, stripped)
        if fast is not None:
            return fast

        # 3. A verdict for a repeat-back the Brain is holding.
        if self.brain is not None and self.brain._pending is not None \
                and self._verdict(norm) is not None:
            return self._delegate(stripped)

        # 4. State-changing pip-bridge work: bridge + host gate.
        cap = route_capability(stripped)
        if cap is not None and cap.state_changing \
                and cap.executor == "pip-bridge":
            return self._start_gated(cap.name, stripped)

        # 5. Everything else is the Brain's: conversation, memory,
        # read-only capabilities, and scheduling under its own rules.
        if self.brain is not None:
            return self._delegate(stripped)
        return VoiceResult(
            "I can't do that from here — the part of Jarvis that "
            "handles conversation isn't running in this process.",
            "refused")

    # ------------------------------------------------------------------
    @staticmethod
    def _verdict(norm: str) -> bool | None:
        if norm in _YES:
            return True
        if norm in _NO:
            return False
        return None

    def _fast_path(self, norm: str, stripped: str) -> VoiceResult | None:
        if norm in _HOME_WORDS:
            return VoiceResult("Home.", "fast-path",
                               hud_commands=[{"cmd": "home"}])
        if norm in _STOP_TALKING:
            return VoiceResult("", "fast-path",
                               hud_commands=[{"cmd": "setCore",
                                              "state": "idle"}],
                               control={"stop_speaking": True})
        if norm in _STOP_ALL:
            return VoiceResult("Stopping everything.", "fast-path",
                               hud_commands=[{"cmd": "setCore",
                                              "state": "idle"}],
                               control={"stop_all": True})
        if norm in _SLEEP:
            return VoiceResult("Going to sleep.", "fast-path",
                               hud_commands=[{"cmd": "setCore",
                                              "state": "idle"}],
                               control={"sleep": True})
        if norm in _WAKE:
            return VoiceResult("I'm up.", "fast-path",
                               hud_commands=[{"cmd": "setCore",
                                              "state": "listening"}],
                               control={"wake": True})
        if norm in _REPEAT:
            return VoiceResult(
                self._last_speech or "I haven't said anything yet.",
                "fast-path", control={"repeat": True})
        if norm in _WAITING:
            return VoiceResult(self._waiting_speech(), "fast-path")
        if norm in _RUNNING:
            return VoiceResult(self._running_speech(), "fast-path")
        m = _OPEN_RE.match(norm)
        if m:
            hit = _match_open(m.group(1))
            if hit is not None:
                slice_id, sub = hit
                name = slice_id.upper()
                if sub:
                    return VoiceResult(
                        f"Opening {name} — {sub}.", "fast-path",
                        hud_commands=[{"cmd": "dashboard",
                                       "slice": slice_id, "sub": sub}])
                return VoiceResult(
                    f"Opening {name}.", "fast-path",
                    hud_commands=[{"cmd": "open", "slice": slice_id}])
        if norm in SLICES:  # a bare slice name opens it
            return VoiceResult(
                f"Opening {norm.upper()}.", "fast-path",
                hud_commands=[{"cmd": "open", "slice": norm}])
        return None

    def _waiting_speech(self) -> str:
        if self.gate is None:
            return ("The approval gate isn't reachable from here, so "
                    "I can't see what's waiting on you.")
        pending = self.gate.pending()
        if not pending:
            return "Nothing is waiting on you — the gate is clear."
        titles = [a["title"] for a in pending[:3]]
        speech = "Waiting on you: " + "; ".join(titles) + "."
        if len(pending) > 3:
            speech += f" And {len(pending) - 3} more."
        return speech

    def _running_speech(self) -> str:
        if self.brain is None:
            return "I can't see the schedule from here."
        upcoming = self.brain.schedule_book.upcoming()
        if not upcoming:
            return "Nothing is booked in the schedule."
        bits = [f"{i['title']} ({i['when']})" for i in upcoming[:3]]
        speech = "Booked: " + "; ".join(bits) + "."
        if len(upcoming) > 3:
            speech += f" And {len(upcoming) - 3} more."
        return speech

    # ------------------------------------------------------------------
    def _start_gated(self, capability: str, heard: str) -> VoiceResult:
        if self.gate is None or self.bridge is None:
            return VoiceResult(GATED_VOICE_REFUSAL, "refused")
        self._pending = {"capability": capability, "heard": heard}
        return VoiceResult(
            speech=(f"I heard: {heard}. That changes things outside "
                    "this conversation, so it goes through the bridge "
                    "and your approval gate — say yes and I'll queue "
                    "it; nothing runs until you tap approve."),
            route="gated", awaiting_confirmation=True)

    def _confirm_pending(self) -> VoiceResult:
        pending, self._pending = self._pending, None
        action = self.gate.propose(
            kind=pending["capability"], title=pending["heard"],
            detail="Voice command, confirmed by repeat-back. Proposed "
                   "with no effect on purpose: the execution is the "
                   "bridge's, on Kevin's tap (dispatch_approved).")
        self._orders[action["id"]] = {
            "capability": pending["capability"],
            "args": {"text": pending["heard"],
                     "title": pending["heard"]}}
        return VoiceResult(
            speech=(f"Queued at the gate as '{pending['heard']}'. "
                    "Your tap is the only step left — approving runs "
                    "it through the bridge."),
            route="gated", gate_action_id=action["id"])

    # ------------------------------------------------------------------
    def handles(self, action_id: str) -> bool:
        """True when this gate action is a voice order of ours, so
        the host's approve handler must dispatch it through the
        bridge instead of calling gate.execute() itself."""
        return action_id in self._orders

    def dispatch_approved(self, action_id: str) -> dict | None:
        """Run a Kevin-approved voice order through the bridge.

        Called by the host AFTER gate.approve() (Kevin's tap) and
        INSTEAD of gate.execute(): the bridge validates the action
        (exists, kind matches, status exactly 'approved') and
        consumes it exactly once via gate.execute() before running
        the capability with verification. Returns the bridge
        response, or None when the action is not a voice order.
        A 'down' response leaves the approval unconsumed (the
        bridge's own rule), so the order stays registered for a
        later dispatch once a host executor exists.
        """
        order = self._orders.get(action_id)
        if order is None or self.bridge is None:
            return None
        try:
            response = self.bridge.handle({
                "id": f"voice-{action_id}",
                "capability": order["capability"],
                "args": order["args"],
                "gate_action_id": action_id})
        except Exception as exc:  # an executor blew up mid-run
            self._orders.pop(action_id, None)
            return {"id": f"voice-{action_id}", "status": "failed",
                    "result": None, "verification": None,
                    "error": f"host executor raised: {exc}"}
        if response.get("status") != "down":
            self._orders.pop(action_id, None)
        return response

    # ------------------------------------------------------------------
    def _delegate(self, text: str) -> VoiceResult:
        reply = self.brain.handle(text)
        return VoiceResult(
            speech=reply.speech, route="brain", brain_reply=reply,
            gate_action_id=reply.gate_action_id,
            awaiting_confirmation=reply.awaiting_confirmation)
