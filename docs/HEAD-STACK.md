# The Head Stack — Interactive Talking-Head Selection (Tool Scout)

Status: **SCOUTED 2026-11-28** (Kevin's Tool Scout gate, ~19:22 EST).
Ranked pick below; the centrepiece implementation follows it.
Companion docs: `docs/PRESENCE.md` (the presence model),
`docs/VISUAL-STACK.md` (front-end/motion selection).

Kevin's decision this gate serves (2026-11-28 ~19:20 EST): **Roboto is
the face** — the whole interactive head, expressive, talking, wired to
the real voice + presence state model. "Jarvis"/the orb is out as the
centrepiece (orb code parked in `presence-web/`, not deleted).

## Kevin's own assets first (checked first, per Tool Scout discipline)

- **The character source exists and is his:** `robot-orchestra-head.png`
  — 663×528 transparent PNG of the Roboto head, present in
  `~/workspace/robot-orchestra-071-build/site/public/` and
  `~/workspace/robot-orchestra-v2-build/site/public/`, and already the
  head used by the Brain Space (`ts-spaces/the-brain/assets/roboto-head.png`)
  and Pocket Pip. This is the same Roboto as the films — identity
  continuity is free.
- **No 3D Roboto model exists anywhere in Kevin's repos** — a full
  workspace sweep found no `.glb`/`.gltf`. Any 3D route means modelling
  + rigging a Roboto GLB (Blender) with the 15 Oculus viseme morph
  targets (+ ARKit face shapes for full expression). That is a real
  work item, recorded below as the upgrade path — not a blocker for
  the live surface.
- The Jarvis repo already carries the other half: Kokoro is the mouth
  (`models/sherpa-onnx-kokoro-multi-lang-v1_1`), and `jarvis/presence.py`
  is the state model the head's expressions hang off.

## The sweep (verified on the repos' own GitHub pages, 2026-11-28)

| Pick | Repo | Stars | Licence | Maintenance | Fit |
|---|---|---|---|---|---|
| **TalkingHead** | [met4citizen/TalkingHead](https://github.com/met4citizen/TalkingHead) | **1,721** (374 forks, 284 commits, 14 releases) | **MIT** | Active — v1.8.x, commits within days of this check | Three.js/WebGL head renderer: GLB avatar + Mixamo rig + ARKit/Oculus blendshapes, real-time lip-sync, built-in **moods** (neutral/happy/angry/sad/fear/disgust/love/sleep), emoji→expression, direct blendshape control (Appendix F), streaming-audio mode (Appendix G), avatar-only/head mode. Used in production research (MIT Media Lab, UVA/Google) and by Hugging Face's in-browser assistant. |
| **HeadTTS** | [met4citizen/HeadTTS](https://github.com/met4citizen/HeadTTS) | ~186 | **MIT** code; Kokoro-82M ONNX model **Apache-2.0** | Active (v1.3) | **The Kokoro bridge.** A Kokoro TTS that emits **audio + phoneme-level timestamps + Oculus viseme IDs directly** — because Kokoro's duration predictor knows phoneme timing before the vocoder runs. In-browser (WebGPU/WASM) or Node server. English-only. |
| **HeadAudio** | [met4citizen/HeadAudio](https://github.com/met4citizen/HeadAudio) | ~60 | **MIT** | Active | AudioWorklet that turns **any audio stream → Oculus viseme values in real time** (MFCC + Gaussian classifier), no transcript/timestamps needed. This is the piece that syncs the head to speech our existing server-side Kokoro already produced. |
| Talking Avatar SDK | [interviewflowai/talking-avatar](https://github.com/interviewflowai/talking-avatar) | small/new (v0.3.0, weeks old) | **MIT** — code, the 1 MB viseme model, and built-in avatars | Very young | Simpler API: feed it audio + a GLB with the 15 Oculus morphs; a ~260k-param NN picks 22 mouth shapes at 10 ms frames, plain JS. Built-in avatars are Microsoft Rocketbox (MIT). Credible #2 — loses on maturity and expression depth (no mood system). |
| Rhubarb Lip Sync | [DanielSWolf/rhubarb-lip-sync](https://github.com/DanielSWolf/rhubarb-lip-sync) | **2,632** | **MIT** | Mature; last push months ago | **Offline lane only:** CLI that turns a voice recording into a mouth-shape timeline. Right tool for *rendered* Roboto clips (the demo video), wrong tool for the live surface. |
| wawa-lipsync | (noted via orbital-puppet devlog) | ~190 | MIT | — | Lightweight FFT→Oculus morph values. A fallback if HeadAudio ever disappoints; not needed while HeadAudio holds. |

**Avoid:** Wav2Lip and the SadTalker-class video models — Wav2Lip was
relicensed **non-commercial/research-only**, and the class needs a GPU
and produces rendered video, not a real-time web head. Live2D Cubism —
proprietary SDK. Ready Player Me avatars — a human-avatar service's
assets, not our robot, and not our IP.

**Licence caveat (TalkingHead):** the *code* is MIT; its bundled sample
avatars/animations/sounds are **not** all commercial-clean. We use none
of them — Roboto is Kevin's own character.

## The ranked pick — a hybrid, honestly

**Roboto's own head + the met4citizen lip-sync engine.** No single
repo gives us a talking *robot* head; the proven parts compose:

1. **Character:** Kevin's Roboto head (asset above). Identity is his,
   pre-loaded by the Robot Orchestra films — zero brand risk.
2. **Lip-sync engine:** HeadAudio's pattern (audio→Oculus visemes,
   real time) fed by our Kokoro speech — and where we control
   synthesis, HeadTTS's lesson applies: pull phoneme timing out of
   Kokoro's duration predictor instead of guessing from amplitude.
   Amplitude-only mouth flap is the demo-drive fallback, never the
   real path.
3. **Expression layer:** TalkingHead's mood vocabulary mapped onto
   `presence.py` states — idle→happy, listening→attentive,
   thinking/working→focused, speaking→talking, confirming (gate)→
   serious + gold, error→worried. Direct blendshape control is the
   API shape to mirror behind the centrepiece seam.
4. **Renderer, two steps:**
   - **Now (live Space):** a layered render in Roboto's likeness —
     head, eye states, and a **viseme-driven mouth** (viseme values
     ride the same `setFrame` seam as the level feed). Ships today,
     honest about being 2D.
   - **Upgrade path (recorded, not built):** model + rig a Roboto GLB
     in Blender with the 15 Oculus viseme morphs + expression shapes,
     then TalkingHead renders it natively — same engine, same seam,
     on web and later in the native Windows layer.

## Why not hand-roll from scratch

The hand-drawn SVG head already in `presence-web/` proved the seam
and the state wiring, and it stays as the fallback render. But its
mouth is one flap on an amplitude envelope — the exact thing this
scout exists to beat. Viseme-shaped mouths (PP actually closes the
lips; aa actually opens) are what make a head read as *talking*, and
that machinery — plus a Kokoro-native timing path — already exists,
MIT-licensed and maintained. We lift the engine, keep our character
and our state model.

*Scout rule honoured: recommends + verifies; installs/vendoring happen
per layer when the centrepiece build locks, with Kevin's go.*
