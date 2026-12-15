# The Presence Layer — Roboto's Head, the Core State Display + Pop-Up Surfaces

> **RENAME NOTE (2026-12-01, Round 2):** the reactor orb is RETIRED.
> The face/presence is **Roboto's bare floating head**; the pie's core
> is **Jarvis's state display**, mirroring Roboto's state. The orb-era
> names in code were renamed the same day (`CORE_MODES`, `CoreFrame`,
> `VoiceLoop.core_frame`, `config.PresenceConfig.form = "roboto-head"`;
> old names survive only as legacy aliases). Read "orb" in the older
> sections below as that retired form.

Status key: **[BUILT]** = code in this repo, tested. **[SPEC]** = designed,
not yet built — host/renderer work, mostly on Kevin's Nitro.

## The core state display [SPEC renderer / BUILT state model]

The settled presence: **Roboto's bare floating head is the face** —
the thing Kevin talks to. The pie's core is **Jarvis's state display**:
a minimal reactive core that mirrors Roboto's state (idle = slow
pulse, listening = lit/breathing, talking = voice bars). The reactor
orb that once held this role is retired — it was never a second
character, and it is no longer the resting form.

The state display is **living and audio-reactive** — never static:

| Loop state | Core mode | Driven by |
|---|---|---|
| idle | slow breathing glow (~0.25 Hz) | internal clock |
| listening | pulses/ripples | **Kevin's voice amplitude** (mic feed) |
| transcribing / thinking / working | its own motion (steady spin-up pulse) | internal |
| speaking | pulses/ripples | **Jarvis's own TTS amplitude** |
| confirming (gate/repeat-back) | attentive, bright, still | — |
| error | alert blink | internal |

The state→mode mapping and the animation-parameter model are
**[BUILT]** in `jarvis/presence.py` (`Presence.frame()` returns mode,
glow, pulse amplitude/frequency, and which level source is driving;
`CORE_MODES` / `CoreFrame` are the current names), fed by
`Ears.input_level()` on the way in and `Mouth.output_level()` on the
way out.

### Renderer [SPEC]

The renderer for the core display is part of the HUD build (see the
HUD spec): the pie's centre core, driven by the same state model.
(The 2026-11-28 orb-renderer research — Three.js shader sphere, dual
AnalyserNode feeds — is superseded with the orb itself; the dual-feed
pattern, mic level in / TTS level out, is what survives, and it is
exactly what `Presence.frame()` already models.)

## Pop-up surfaces [SPEC vocabulary BUILT / renderer SPEC]

When Jarvis is working or showing something, it opens **pop-up panels
and actual browser windows** around the head — not just a chat box.
The vocabulary and payloads are **[BUILT]** (`PanelIntent` in
`jarvis/presence.py`; the Brain emits them, the phone server returns
them):

- `result` — a finished result Jarvis is showing Kevin.
- `approval` — a draft/action awaiting Kevin's tap at the gate.
- `schedule` — the calendar/reminder view for a scheduling flow.
- `browser` — a browser window Jarvis is driving for a task.
- `status` — a working surface for a long-running task.

The renderer (window manager that opens/positions these around the
head on the Nitro) is host work, sequenced with the desktop build.

## Native Windows behaviour [SPEC — Kevin, 2026-11-28 ~17:40 EST]

Kevin's words: "It pops up like native Windows — like fucking
browsers and stuff — and goes through. Takeovers."

Requirement: on Windows, Jarvis's pop-up surfaces are **real native
Windows windows** — native panels for results, approvals and status —
and the `browser` surface is an **actual browser window** that Jarvis
opens, navigates and works through the task in (takeover-style), NOT
an embedded webview or a fake in-app page. The head summons these
windows; web work happens in the real browser Jarvis controls.

Sequencing: the PyInstaller desktop build is the shell; native-window
management + browser-takeover behaviour is the next build layer after
it.

## On-demand visual pop-ups [SPEC — Kevin, 2026-11-28 ~17:41 EST]

Kevin's words: "It has a brain that pops up if I want — like visual
kind of news reports and stuff. If I want it, pop up. Get out of
there."

Requirement: Jarvis surfaces **visual pop-up reports on demand** —
visual news reports, results and summaries rendered as native pop-up
cards/panels (not walls of text read aloud), and the **Brain view
itself pops up when he asks for it**. Rules:

- **Summoned by voice** — he asks, it appears.
- **Dismissed just as fast** — "get out of there" (or any dismissal)
  and it's gone instantly.
- Pop-ups **never linger, never block his screen, never need clicking
  through tabs to close**.

On-demand, visual, and gone when told.

## Widgets, including ones that don't exist yet [SPEC — Kevin, 2026-11-28 ~17:42 EST]

Kevin's words: "They're like all little widgets, right? … Even if we
don't have a widget for it, can it on the fly make it and put it in?"

Requirements:

- The pop-up surfaces are **widgets** — small, self-contained visual
  cards/panels.
- Jarvis is **NOT limited to pre-built widgets**. When Kevin asks for
  a view or report with no widget yet, Jarvis **generates the widget
  on the fly** — composing the layout from the data (title, key
  numbers, visuals) — and pops it up natively, with the same
  summon/dismiss behaviour as the built-in ones.
- A generated widget that gets used repeatedly **can be saved as a
  standing widget**.

## The daily report is a slideshow [SPEC — Kevin, 2026-11-28]

When Kevin asks for the daily report, it renders as a **visual
slideshow widget** — execution-style slides (what ran, the results,
what's next) that he can flip through or let play, then dismiss like
any other widget.

## The head dock [SPEC — Kevin, 2026-11-28 ~17:44 EST, placement correction]

Kevin's correction: "No, no — that's in a different layer. That's
right there underneath his little thing. It should have like a goal
thing, like a tab thing you could click on or call on."

The head carries a **dock of small tabs/widgets directly underneath
it** — the everyday call-able widgets live there: **goals, daily
report, weather, notes, mail, activity**. Each dock tab is summoned
two ways: **click it, or call it by voice** — and it pops up right
there at the head. (Per the head-only correction below, the dock sits
behind the summon layer at rest — one tap away, not on screen.)

**Goals is a head-dock tab**, not part of the connections / identity
/ operations settings layer. The dock rule: one tap or one voice call
away, never buried in menus or settings layers.

## Kevin's presence corrections [BUILT — web surface, 2026-11-28 ~19:53–19:59 EST]

Three corrections from Kevin, applied to the live web presence
surface (`presence-web/`) the same evening:

1. **Head-only default.** Kevin: "A fucking head. Just a head and
   then if you wanted to call up on the widget it will pop up." The
   resting view is Roboto's **bare head only** — no dock, no panels,
   no widgets, no chrome. Widgets/panels pop up only when called up
   (tap the head / summon), float over the head view, and dismissing
   them returns to just the head. The drive controls, the dock, the
   generate bar, the first-run strip and the footer all live in the
   summon layer now, not the resting view. (This refines the dock
   section above: the dock is one tap away — behind the summon, not
   on screen at rest.)
2. **The face is the static site look.** Kevin didn't like the
   animated eyes/mouth rig. The expressive rig is **removed**: no
   viseme mouth-shaping, no expressive eye animation (no happy/worry
   shapes, no blinking, no glancing). The face is Roboto as he
   appears on the Robot Orchestra site — calm, static-style eyes, a
   simpler mouth. Two motions survive: a subtle idle breath/bob on
   the whole head, and the gate state turning him gold. The
   expressive talking-head stack (met4citizen TalkingHead / HeadAudio
   / HeadTTS) stays documented in `docs/HEAD-STACK.md` as the
   **upgrade path** — it is not the face Kevin wants here.
3. **Hint bubble.** One small speech bubble beside the head on first
   load, in Roboto's voice, telling the user how to activate him —
   tap him, or say "hey, robot", and the tools pop up. It fades
   after the first summon. Resting view = head + that bubble,
   nothing else.
