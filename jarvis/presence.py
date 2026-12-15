"""PRESENCE — Jarvis's state display (the core) and its pop-up surfaces.

Settled presence (Kevin, locked 2026-11-28 / 2026-12-01): **Roboto's
bare floating head is the face** — the thing Kevin talks to. The pie's
core is **Jarvis's state display**: it mirrors Roboto's state, it does
not replace him. The reactor orb is RETIRED (superseded 2026-11-28 by
the head); the orb-era names in this module were renamed 2026-12-01
(Round 2) — ``CORE_MODES`` / ``CoreFrame`` / ``VoiceLoop.core_frame``
are the current names, with the old orb names kept as aliases.

The state display is **living and audio-reactive**, never static:
  - ``idle``      — slow breathing glow.
  - ``listening`` — pulses/ripples driven by KEVIN's voice amplitude
                    (the mic level feed from the Ears side of the loop).
  - ``speaking``  — pulses/ripples driven by JARVIS's own TTS output
                    amplitude (the level feed from the Mouth).
  - ``working``   — its own motion (task running, gate queue busy).
- When working or showing something, Jarvis opens **pop-up panels and
  actual browser windows** around the head — results, drafts awaiting
  approval, browser windows it drives. Not just a chat box.

WHAT'S BUILT IN v1: the state mapping and the animation-parameter
model in this module (pure, tested), plus panel intents the loop
emits. WHAT'S NOT BUILT: the desktop renderer itself (the HUD pie +
panel manager on Kevin's Nitro) — that's host UI work, spec'd in
docs/PRESENCE.md. Nothing here pretends otherwise.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

# Loop state -> core display mode. The loop's state names live in
# loop.py; the mapping is deliberately total: every loop state has a
# core mode.
CORE_MODES = {
    "idle": "breathing",
    "listening": "reactive_input",
    "transcribing": "working",
    "thinking": "working",
    "speaking": "reactive_output",
    "confirming": "attentive",       # repeat-back / awaiting Kevin's word
    "working": "working",
    "error": "alert",
}


@dataclass
class CoreFrame:
    """One animation frame's parameters for the core state display."""
    mode: str
    glow: float          # 0..1 base brightness
    pulse: float         # 0..1 ripple amplitude right now
    pulse_hz: float      # ripple frequency
    level_source: str    # "mic" | "tts" | "internal" | "none"
    level: float         # the raw level driving this frame


class Presence:
    """Computes core state-display parameters from loop state + levels.

    Natural implementation route (docs/PRESENCE.md): the renderer calls
    :meth:`frame` at ~30fps; ``mic_level`` comes from the loop's live
    input tap while listening, ``tts_level`` from the Mouth's
    ``output_level()`` while speaking.
    """

    def __init__(self, started_at: float | None = None):
        self._t0 = started_at if started_at is not None else time.time()

    def frame(self, loop_state: str, mic_level: float = 0.0,
              tts_level: float = 0.0, now: float | None = None) -> CoreFrame:
        now = time.time() if now is None else now
        mode = CORE_MODES.get(loop_state, "breathing")
        t = now - self._t0
        if mode == "breathing":
            # Slow breathing glow: ~0.25 Hz sine between 0.35 and 0.6.
            glow = 0.475 + 0.125 * math.sin(2 * math.pi * 0.25 * t)
            return CoreFrame(mode, glow, pulse=0.08, pulse_hz=0.25,
                            level_source="none", level=0.0)
        if mode == "reactive_input":
            lvl = _clamp(mic_level)
            return CoreFrame(mode, glow=0.45 + 0.45 * lvl, pulse=lvl,
                            pulse_hz=2.0 + 6.0 * lvl,
                            level_source="mic", level=lvl)
        if mode == "reactive_output":
            lvl = _clamp(tts_level)
            return CoreFrame(mode, glow=0.5 + 0.45 * lvl, pulse=lvl,
                            pulse_hz=2.0 + 5.0 * lvl,
                            level_source="tts", level=lvl)
        if mode == "working":
            # Its own motion: steady spin-up pulse, input-independent.
            pulse = 0.4 + 0.2 * math.sin(2 * math.pi * 1.2 * t)
            return CoreFrame(mode, glow=0.65, pulse=pulse, pulse_hz=1.2,
                            level_source="internal", level=pulse)
        if mode == "attentive":
            return CoreFrame(mode, glow=0.8, pulse=0.15, pulse_hz=0.8,
                            level_source="none", level=0.0)
        # alert
        blink = 0.5 + 0.5 * math.sin(2 * math.pi * 2.0 * t)
        return CoreFrame(mode, glow=0.4 + 0.5 * blink, pulse=0.3,
                        pulse_hz=2.0, level_source="none", level=0.0)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


# -- pop-up surfaces -----------------------------------------------------
# Panel intents: the brain/loop emits these; the host renderer opens the
# matching surface around the head. v1 defines the vocabulary and the
# payloads; the renderer is host work (docs/PRESENCE.md).

PANEL_KINDS = {
    "result": "A finished result Jarvis is showing Kevin.",
    "approval": "A draft/action awaiting Kevin's tap at the gate.",
    "browser": "A browser window Jarvis is driving for a task.",
    "schedule": "A calendar/reminder view for a scheduling flow.",
    "status": "A working/status surface for a long-running task.",
}


@dataclass
class PanelIntent:
    kind: str
    title: str
    payload: dict

    def __post_init__(self):
        if self.kind not in PANEL_KINDS:
            raise ValueError(f"Unknown panel kind '{self.kind}'. "
                             f"Known: {sorted(PANEL_KINDS)}")


# -- legacy aliases (orb era, retired 2026-12-01) -------------------------
# Kept so older host code and saved references keep working; new code
# uses CORE_MODES / CoreFrame.
ORB_MODES = CORE_MODES
OrbFrame = CoreFrame
