<p align="center">
  <img src="docs/assets/banner.svg" alt="JARVIS — local-first AI command center, Qwen-powered brain" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/tests-200%20passing-brightgreen?style=for-the-badge" alt="200 tests passing">
  <img src="https://img.shields.io/badge/brain-Qwen4--35B--A3B-6C3CE9?style=for-the-badge" alt="Brain: Qwen4-35B-A3B">
  <img src="https://img.shields.io/badge/local--first-offline%20voice%20loop-0AA2C0?style=for-the-badge" alt="Local-first: offline voice loop">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-0078D6?style=for-the-badge" alt="Platform: Windows and Linux">
  <img src="https://img.shields.io/badge/branch-jarvis--qwen--brain-E8B33C?style=for-the-badge" alt="Branch: jarvis-qwen-brain">
</p>

# Jarvis — Kevin's personal voice assistant

**Jarvis is a full voice front-end to EVERYTHING Pip does — not a
limited assistant.** Kevin, verbatim: *"Yeah, everything. Do whatever
I do — do whatever I say."* Whatever Kevin says, Jarvis does: the same
capability set as Pip (builds, research, outreach, running his
systems, memory, scheduling, all of it), voice-first, and the same
approval gate on consequential actions. **Parity law: if Pip can do
it in chat, Jarvis's job is to do it from speech.** Scheduling,
search, scraping — those are examples of the general rule, not the
boundary of it.

> **PRESENCE — SETTLED (2026-12-01, Kevin's locked correction of
> 2026-11-28; rename completed Round 2, 2026-12-01):** the
> face/presence is **Roboto's bare floating head** — no box, no
> frame. The pie's core is **Jarvis's state display**, mirroring
> Roboto's state; the reactor orb is **RETIRED**. The orb-era naming
> has been renamed in the code and docs (`CORE_MODES`, `CoreFrame`,
> `VoiceLoop.core_frame`, `config.PresenceConfig` with
> `form = "roboto-head"`, `docs/PRESENCE.md`); old names survive
> only as legacy aliases. Any "orb" still printed below is stale
> wording under this note.

## Inside the HUD

*UI concept visuals (SVG, drawn to the spec in `docs/PRESENCE.md` and
the Dec 14 HUD research) — the reactor-core command center, the
swappable-brain wiring, and God's Eye mode.*

**The command center** — the pie-core's ring segments are live data
(task progress, worker count, queue depth); motion, not colour, says
which state Jarvis is in:

![Reactor-core command center — UI concept visual](docs/assets/panel-command-center.svg)

**The swappable brain** — the Brain talks to one LLM-backend
interface; tonight's build wires Kevin's local Qwen4-35B-A3B as the
default, and any OpenAI-compatible endpoint is a config swap
(`docs/LLM-BRAIN.md`):

![Swappable-brain architecture diagram](docs/assets/panel-brain-architecture.svg)

**God's Eye** — a mode, not the resting face: live feeds, map and
tracking under one reticle, with gold reserved for the moments that
need Kevin's call:

![God's Eye mode — UI concept visual](docs/assets/panel-gods-eye.svg)

## The laws this architecture serves

1. **The 98/2 job split.** *"It's just gotta do 98% of my task."*
   Jarvis executes ~98% of task work end to end — research, building,
   drafting, checking, running his systems, scheduling anything he
   says. Kevin's 2% is **directing and approving at the gate**. The
   Brain therefore doesn't just answer questions: it plans tasks and
   carries them to the gate (`TaskPlan`), where Kevin's tap is the
   only step left.
2. **The Takeover Principle (design law).** *"You're supposed to take
   over my fucking shit."* Jarvis runs Kevin's operations end to end.
   Kevin is never handed homework steps the system can do itself; his
   only touches are the ones physically his (entering a card or
   password into a secure form, his tap at the gate). **Any flow that
   ends with "then the user does X manually" where X isn't a
   hands-only step is a spec violation.**
3. **The gate is where the 2% lives.** Listening, speaking, recalling
   and drafting are free. Anything that changes state outside the
   conversation — sending, posting, buying, running commands, booking
   on his behalf, recurring jobs — is proposed to the approval gate
   and executes only on Kevin's approval, exactly once, never if
   rejected (`jarvis/gate.py`, mirroring the Agent Company OS gate).
4. **Grounded or silent.** Answers come from memory or are admitted
   as unknown. Jarvis never invents a fact, a transcript, or a result.
   Backends that can't run report exactly why.
5. **Repeat-back before consequences.** Before anything consequential,
   Jarvis repeats what it heard and what it's about to do, and waits
   for Kevin's spoken yes.

## Architecture

```
            ┌───────────────────── presence ─────────────────────┐
            │  reactor orb (audio-reactive)   pop-up panels/browser │
            └───────▲───────────────────────────────▲──────────────┘
              mic level                        TTS level / intents
   Kevin ──► EARS ──► WAKE/VAD/TURN ──► VOICE LOOP ──► MOUTH ──► Kevin
   (voice)   STT        front-end       state machine    TTS
                                            │
                                            ▼
                                          BRAIN ──► capability router
                                          │  │        (research, build,
                                          │  │         outreach, systems…)
                                          │  ├─► Memory in a Box (pack/recall)
                                          │  ├─► Scheduler (speech → booked)
                                          │  └─► TaskPlans ──► GATE ──► Pip bridge
                                          │                     (Kevin's 2%)
                                          └─► phone client server (thin client:
                                              phone = ears + mouth + orb,
                                              brain stays on Kevin's machine)
```

## The v1 stack (research brief, 2026-11-28)

Full brief: `~/workspace/your_files/jarvis-voice-modules-research-2026-11-28.md`.
One runtime — **sherpa-onnx** — can serve the ears, VAD, phone ears and
the mouth: a single Apache-2.0, Windows-friendly dependency for the
whole audio front-end.

| Layer | v1 pick | Status in this repo |
|---|---|---|
| Wake word | openWakeWord + **self-trained "Jarvis" model** | Interface + adapter; transcript wake word is the working v1 path. Training the model is a one-time <1 hr Colab job (Kevin's step — the model is his voice's gatekeeper). Porcupine avoided: AccessKey-gated. |
| VAD | Silero VAD (ONNX, MIT) via sherpa-onnx | Adapter built (`audio_frontend.SileroVad`); drives endpointing + barge-in. |
| Turn detection | Pipecat Smart Turn v3, standalone ONNX (BSD-2) | **Built and proven** (`audio_frontend.SmartTurnDetector`): real inference on this VM (JFK clip → 0.72 turn-complete). The model eats Whisper log-mel features, not waveform — computed in numpy by `whisper_log_mel`; the v1 adapter's raw-waveform feed was wrong and is fixed. |
| Barge-in | Silero VAD during playback + stop/flush rule | Built in the loop (`VoiceLoop.barge_in`). |
| **Ears** | **Parakeet TDT 0.6B v3 via sherpa-onnx** (int8, CPU) — default | Built (`ears.ParakeetEars`). ~0.10 s end-of-speech latency vs ~1.37 s for faster-whisper in independent tests. |
| Ears (control) | faster-whisper (large-v3-turbo on the Nitro; tiny in the VM venv) | Built (`ears.FasterWhisperEars`). The bake-off still decides on Kevin's mic/vocabulary. |
| **Mouth** | **Kokoro-82M**, voice `am_michael` — **weights pinned + SHA-256 verified** (`496dba11…` prefix; the HF account was briefly taken over in Nov 2026 — never pull "latest") | Built (`mouth.KokoroMouth`) via the kokoro package or sherpa-onnx. **Synthesis proven on this VM via sherpa + the multi-lang v1_1 model** (see below); playback is host wiring. |
| Loop | Thin hand-rolled loop modelled on HF speech-to-speech, LLM slot = this Brain | Built (`loop.VoiceLoop`). No framework adopted: none provides wake word, memory, or the gate. |
| Orb | Custom Three.js shader sphere, dual AnalyserNodes (mic + TTS) | State model built (`presence.py`); renderer spec'd in `docs/PRESENCE.md`. |
| Visual stack | Anime.js (widget motion) + Three.js (orb) + shadcn/ui on Radix (widget shells) + Lottie/Rive (accents) | Selection verified 2026-11-28 in `docs/VISUAL-STACK.md` (stars + licence per repo; GSAP and Remotion flagged custom-licence). Nothing vendored yet. |
| Phone | Thin client → this brain; Moonshine via sherpa-onnx as on-phone fallback ears | Text endpoint built (`server.py`); voice streaming is roadmap. |

**Avoided, on the record:** TEN Framework (licence bans end-user-device
hosting — literally Jarvis's shape), Porcupine (AccessKey), Chatterbox
(retired Aug 2026), F5-TTS / XTTS (non-commercial weights), Parakeet
via NeMo on Windows (right model, wrong runtime), LiveKit's best turn
detector (cloud inference).

## Capability inventory (named, routed — `jarvis/capabilities.py`)

- **memory-recall / memory-store** — answer from Memory in a Box; store
  what Kevin says, with its source. *(local, built)*
- **schedule** — book events, reminders, recurring jobs straight from
  speech: parsed → confirmed back by voice → booked. Recurring and
  outward-facing items go through the gate. *(local, built)*
- **web-search** — live web search on anything. *(Pip bridge)*
- **news-search** — live news and world-politics search. *(Pip bridge)*
- **public-records** — property/assessor records, corporate filings,
  court and registry records. *(Pip bridge)*
- **web-scrape** — scrape pages/sites into structured data. *(Pip bridge)*
- **build** — software, documents, pages, media, carried to the gate.
  *(Pip bridge, gated)*
- **run-systems** — run Kevin's systems and standing programmes, report
  real status. *(Pip bridge, gated)*
- **outreach** — draft free, send gated. *(Pip bridge, gated)*
- **commerce** — buying/selling/payments. Always gated, always
  confirmed back first. *(Pip bridge, gated)*

"Pip bridge" = Jarvis plans the work order; Pip's own stack executes
it on the host — same tools, same data, same memory. That's what
parity means mechanically.

## What actually runs today (this VM, verified 2026-11-28)

- **Test suite: 184 tests ran, 183 passed, 1 skipped (Kokoro unavailable: Neither Kokoro runtime is available: No module named 'sherpa_onnx'. Kevin's Kokoro chain runs on his own stack; wire it on the target machine or use the system fallback.) — run 2026-12-01 in ~/workspace/jarvis with `python3 scripts/test_count.py`** — the canonical line,
  GENERATED by `python3 scripts/test_count.py` (which runs
  `python3 -m unittest discover -s tests` and prints the line —
  never hand-type the count). The suite covers:
  gate discipline, loop state machine + barge-in, brain grounding
  (including packing from the **real** Memory in a Box), repeat-back →
  gate flow, scheduling parse/book/gate rules, core state-display mapping,
  ears/mouth/front-end interface contracts, the phone server end
  to end, the voice binding (fast path, host-gate routing, R1/R2
  regressions), and the packaging layer (path resolution, model manifest,
  download/hash/extract, device reporting, launcher).
- **The brain, gate, scheduler, loop, presence model and phone server
  are real, working code** — headless today via the CLI and the HTTP
  endpoint (the mouth falls back to text-only `NullMouth` here; see
  below).
- **Ears bake-off harness**: `jarvis ears-test <wav>` runs one file
  through every backend and reports text, wall time and RTF, with
  unavailable backends reported honestly.
- **First bake-off result (this VM, 2026-11-28, JFK sample, 11 s)** —
  both backends really ran here:
  - **Parakeet TDT 0.6B v3** (sherpa-onnx, int8, CPU): word-perfect
    *with punctuation* — "And so, my fellow Americans, ask not what
    your country can do for you. Ask what you can do for your
    country." — 6.1 s decode (RTF 0.56) on this throttled shared VM.
  - **faster-whisper (tiny)**: same words, no punctuation, 3.4 s
    (RTF 0.31). Tiny is a much smaller model — the Nitro bake-off
    uses large-v3-turbo before any verdict.
  - Also found live: faster-whisper's PyAV decode path breaks against
    current PyAV (the known clash) — Jarvis decodes wav itself and
    hands the model an array, so the clash can't bite.
- **Silero VAD really runs here** (sherpa-onnx): 4 speech segments
  detected on the JFK clip, matching its speech/pause pattern.
- **Kokoro synthesis really runs here** (sherpa-onnx route, multi-lang
  v1_1 model, downloaded by the first-run setup code): a test sentence
  synthesised to a real 3.8 s wav on this VM. Two honest caveats: the
  default `sherpa_sid=0` is not yet confirmed as `am_michael` (the
  v1.1 sid map gets confirmed by ear on the Nitro), and the sherpa
  lexicon tokenizer *skips* out-of-vocabulary words ("Kevin" and
  "Jarvis" were dropped from the test sentence) — a custom lexicon
  list is the queued fix. Also found: the older kokoro-en-v0_19
  archive's espeak path errors with "No lexicon available" on current
  sherpa-onnx builds, which is why v1_1 is the default.
- **Smart Turn v3 really runs here**: the model was fetched by
  `jarvis setup` and scores the JFK clip at 0.72 turn-complete.
- **Not yet proven here**: openWakeWord (needs the self-trained
  model) and live audio playback (no speakers on this VM — synthesis
  is proven, the sound card is the Nitro's job).

## What needs Kevin's hardware / hands

- **His mic and the Nitro.** All published latency/WER numbers are
  other people's voices on other machines. The bake-off (below) runs
  on Kevin's real mic; the Nitro's GPU is still unconfirmed, so CPU
  numbers are the planning basis.
- **Audio devices.** This VM has no microphone and no speakers —
  live listen/speak wire up on the Nitro. Kokoro synthesis is proven
  here (it writes real speech to a wav); playback is host wiring.
  First-run setup probes Windows mic/speaker counts via winmm and
  reports them plainly.
- **The self-trained wake-word model** (openWakeWord Colab, <1 hr,
  synthetic speech). Until it exists, the loop wakes on the wake word
  in the transcript — workable, not always-on.
- **Model downloads** land in `models/` via `jarvis setup`
  (Parakeet int8, Silero VAD, Kokoro v1_1, Smart Turn). Large files
  are git-ignored.

## The ears bake-off

    .venv/bin/python -m jarvis ears-test models/jfk.wav

…then on the Nitro, with Kevin's mic: ~40 fixed utterances (plain
commands, dictation, and **his vocabulary** — SquaresUp, AgencyLead,
Robot Orchestra, buyer names, addresses, dollar figures), in quiet and
in room noise. Measure end-of-speech→final-text latency, WER,
numbers/dates fidelity, short-command reliability ("yes", "stop"),
CPU cost. **Decision rule from the brief: Parakeet keeps the default
unless it loses on Kevin-vocabulary WER or short commands — speed only
matters if the words are right.**

## Quickstart

    python3 -m venv .venv && .venv/bin/pip install faster-whisper sherpa-onnx
    python3 -m unittest discover -s tests        # 184 tests, stdlib only
    python3 -m jarvis setup                       # first-run: models + checks
    python3 -m jarvis demo                        # full loop, fake ears/mouth
    python3 -m jarvis say "remind me tomorrow at 9 am to call Nolan"
    python3 -m jarvis serve                       # phone client on :8765
    python3 -m jarvis gate list                   # what's waiting on Kevin

## Build your Jarvis.exe (Windows desktop download)

Kevin's call (2026-11-28): Jarvis ships as a **local desktop
download** — a `Jarvis.exe` that runs entirely on his machine: mic,
speakers, local models, $0 running cost, offline after setup. It's
also the sellable product form (the Phone Hands portable-zip model).

**Decisions, and why:**

- **PyInstaller, onedir (portable folder), not onefile.** The build
  produces a `Jarvis` folder — `Jarvis.exe` + `_internal\` (Python
  runtime and the sherpa-onnx / ctranslate2 / onnxruntime native
  libraries). Onefile would unpack to a temp dir on every launch and
  fight the models layout below.
- **Models are NOT bundled in the exe.** They're ~1 GB (Parakeet
  alone is a 487 MB download); baking them in makes every rebuild a
  1 GB+ artifact and they never change. Instead, **first launch runs
  setup** (`jarvis/launcher.py` → `jarvis/setup_models.py`): it
  downloads Parakeet, Silero VAD (SHA-256 pinned), Kokoro v1_1 and
  Smart Turn v3 from the canonical sherpa-onnx / HF releases into
  `models\` **beside the exe**, verifies them, and reports anything
  missing with exactly what Jarvis loses without it (e.g. no Kokoro →
  Windows system voice via SAPI, ears unaffected). After that one
  download, the **voice loop** runs fully offline — "fully offline"
  applies to the loop only; tool capabilities (web search, phone
  calls, satellite tiles, n8n) are network capabilities and are
  labelled as such wherever claimed. If the build machine
  already has the models in the repo's `models\`, the build script
  copies them into the folder so it works offline out of the box.
- **Paths follow the exe, not the shortcut.** `jarvis/app_paths.py`:
  frozen → home is the exe's folder, so `models\` and `state\` sit
  beside `Jarvis.exe`, outside `_internal\` — user-writable, survives
  exe rebuilds, zips as-is. (`$JARVIS_APP_HOME` overrides; the bare
  `$JARVIS_HOME` is deliberately ignored — other software owns that
  name, a collision found by a real failing run on the build VM.)
- **Console window, no UPX, no torch.** v1's surface is the console
  (setup report, gate, server log — hiding it would hide the point);
  UPX trips antivirus false positives; the mouth runs Kokoro through
  sherpa-onnx, so the torch-based `kokoro` pip package is excluded
  from the bundle (~2 GB of dead weight).
- **Double-click behaviour:** no arguments → first-run setup, audio
  device check (winmm mic/speaker counts), then the brain +
  phone-client server stay up in the window. With arguments, the exe
  is the full CLI (`Jarvis.exe ears-test …`).

**Build it (on the Nitro — PyInstaller does not cross-compile, so a
real Windows binary cannot be produced on this Linux VM):**

1. Clone/copy this repo to the Windows machine.
2. Install Python 3.11+ from python.org (tick "Add python.exe to
   PATH").
3. Run the one command:

       build-windows.bat

   It creates `.venv`, installs dependencies + PyInstaller, **runs
   the test suite (a red suite stops the build)**, builds via
   `packaging\jarvis.spec`, copies in any pre-downloaded models, and
   zips the result to `dist\Jarvis-portable.zip`.
4. Unzip anywhere, double-click `Jarvis.exe`. First launch downloads
   the models (one time, ~1 GB) unless step 3 already copied them.

**Portable folder layout:**

    Jarvis\
      Jarvis.exe        the app (double-click)
      _internal\        Python runtime + native libs (PyInstaller)
      models\           downloaded on first run (or copied at build)
      state\            memory + schedule — Kevin's data, stays local
      README.md

**Verified here vs the first Nitro run.** Verified on this VM: the
spec parses and encodes the decisions above (unit-tested); the build
script's logic and test-gate ordering (unit-tested); first-run setup
end to end against the real upstreams — every manifest URL answered
HTTP 200, Smart Turn was fetched by the production code path, and the
full model set (Parakeet, VAD, Kokoro, Smart Turn) sits working in
this repo's `models\` right now, with synthesis and turn-detection
inference both proven on real audio. The first Nitro run must prove:
the PyInstaller build itself, the exe starting on a double-click,
winmm mic/speaker counts on real hardware, live mic → ears → brain →
Kokoro → speakers, and the `am_michael` sid by ear.

## v1 scope vs roadmap

**v1 (this repo):** loop state machine + barge-in; Parakeet +
faster-whisper ears behind one interface with the bake-off harness;
Kokoro mouth behind the same style of interface (+ system/null
fallbacks); Silero VAD + Smart Turn adapters; brain with Memory in a
Box packing, repeat-back, capability routing, task plans to the gate;
speech scheduling (local book; gate for recurring/outward); gate with
exactly-once execution; phone-client text endpoint; orb state model +
panel vocabulary.

**Roadmap:** the orb renderer + panel window manager on the Nitro
(Three.js, dual AnalyserNodes); always-on openWakeWord with the
self-trained model + Kevin-voice verifier; live streaming audio
(mic → loop → speakers) and phone voice streaming (WebSocket/WebRTC,
HF speech-to-speech as the reference); Moonshine on-phone fallback
ears; Smart Turn wired into live endpointing; calendar sync of the
ScheduleBook to Kevin's real calendar; streaming Parakeet partials if
the orb/early-prefetch ever needs them (sherpa streaming transducers,
same dependency).
