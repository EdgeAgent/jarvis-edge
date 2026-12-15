# The Visual Stack — Front-End / Motion Selection

Status: **[SPEC]** — selection only, **nothing vendored yet**. Every
repo below was verified on its actual GitHub page on 2026-11-28
(stars + licence read off the repo), except where a date says
otherwise. Kevin's rule applies: patterns + verified facts first;
the install decision comes later, per layer.

The presence model this serves lives in `docs/PRESENCE.md`: the
living reactor orb, native pop-up widgets summoned/dismissed by
voice, widgets generated on the fly, the daily report as a visual
slideshow, and the orb dock.

## Kevin's earlier design picks (these take priority)

Kevin has been collecting this stack for weeks — the picks below are
his, on the record, and the Jarvis shortlist is built around them:

- **2026-11-06 — the desk-visual scout.** Kevin: "find some UI or
  whatever maybe some anime JS GitHub repository." Verified live
  that day: Anime.js (★74,352 at the time), GSAP (★30,239),
  tsParticles (★9,076, MIT), TradingView Lightweight Charts
  (★17,782, Apache-2.0), Apache ECharts (★67,690). Kevin then chose
  the build: **Anime.js drives the flow** + Lightweight Charts for
  the real-data end chart.
- **2026-11-15 — Anime.js for agent pop-ups.** In Robot Orchestra
  V2, Kevin directed that calling an agent by name makes its window
  **pop up, animated — and suggested Anime.js for the pop-up
  animation**. That is the direct precedent for Jarvis's widget
  summon/dismiss motion.
- **2026-11-09 — the "Vesper" share.** Kevin shared a Textura Agency
  reel: a single-file page with **Three.js particle scenes — an orb
  morphing into a galaxy, then a brain with firing synapses**. That
  morphing-orb visual language is the reference point for the Jarvis
  orb's richer states.
- **2026-11-23 — Remotion.** Adopted as one of the four patterns in
  Majordomo v0.9.0 at Kevin's order (programmatic video). Relevant
  here for *exported* slideshow reports — see the licence flag.
- Also shared/checked, noted for completeness: OpenMotion
  (nexu-io/openmotion, Apache-2.0, ~10K stars, checked 2026-11-15 —
  agentic video studio; video lane, not widget UI) and
  Editable-Design (yejy53/editable-design, shared 2026-11-24 —
  designs kept editable as real layers; a design-tooling idea, not
  a front-end library).

## The verified companion set (checked 2026-11-28)

| Pick | Repo | Stars | Licence | Its job in Jarvis |
|---|---|---|---|---|
| **Anime.js** | [juliangarnier/anime](https://github.com/juliangarnier/anime) | ~73K (74,352 on 2026-11-06) | MIT | **Primary widget motion layer** — pop-up summon/dismiss, dock-tab motion, stagger, spring easings, SVG + scroll-linked moves inside report widgets. Kevin's pick, twice. |
| **Three.js** | [mrdoob/three.js](https://github.com/mrdoob/three.js) | 119,651 | MIT | **Orb rendering** — the custom shader sphere on dual AnalyserNodes (already the pick in `docs/PRESENCE.md`). |
| **Motion** | [motiondivision/motion](https://github.com/motiondivision/motion) | 35,732 | MIT | **Conditional alternate** — layout transitions, springs and gestures *if* the widget shell is built in React. Overlaps Anime.js: one primary motion engine per surface, never two fighting. Default stays Anime.js (framework-agnostic, no React assumption). |
| **GSAP** | [greensock/GSAP](https://github.com/greensock/GSAP) | 31,427 | ⚠️ Custom — see flags | **Heavy timeline sequencing** — slideshow-report choreography and multi-widget scenes, if Anime.js timelines fall short. |
| **Lottie** | [airbnb/lottie-web](https://github.com/airbnb/lottie-web) | 32,654 | MIT | **Micro-animation accents** — designer-made status ticks, gate/approval flourishes, loading states inside widgets (After Effects → JSON, rendered natively). |
| **Rive** | [rive-app/rive-wasm](https://github.com/rive-app/rive-wasm) | 1,040 | MIT | **Interactive state-machine graphics** — widget illustrations and orb-adjacent badges that react to state (listening / working / done). Optional accent layer; smaller ecosystem. |
| **tsParticles** | [tsparticles/tsparticles](https://github.com/tsparticles/tsparticles) | 9,135 | MIT | **Ambient particle fields** — orb halo/atmosphere, depth behind widget backdrops. Scouted by Kevin 2026-11-06. |
| **Radix Primitives** | [radix-ui/primitives](https://github.com/radix-ui/primitives) | 19,633 | MIT | **Widget plumbing** — accessible popover/dialog/tooltip behaviour and focus management for native-style pop-ups. Unstyled; Jarvis's look stays ours. |
| **shadcn/ui** | [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | 129,341 | MIT | **Widget shells, fast** — copy-in components (built on Radix) for the everyday widgets: daily report, weather, notes, goals, mail. Code we own, not a runtime dependency. |
| **Remotion** | [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | 76,353 | ⚠️ Custom — see flags | **Exported video reports** — rendering the daily slideshow to a shareable MP4. NOT the live in-app slideshow (that's the widget shell + Anime.js). Kevin already runs the pattern (Majordomo, 2026-11-23). |

### Data widgets (from Kevin's 2026-11-06 sweep; stars as verified that day)

| Pick | Repo | Stars (2026-11-06) | Licence | Its job in Jarvis |
|---|---|---|---|---|
| **Lightweight Charts** | tradingview/lightweight-charts | 17,782 | Apache-2.0 | Real-data charts inside widgets (markets, tracked numbers) — TradingView's own library; Kevin's 2026-11-06 end-chart pick. |
| **Apache ECharts** | apache/echarts | 67,690 | Apache-2.0 | Heavier dashboards when a widget needs full charting (goals progress, multi-series reports). |

## Licence flags (read before any install)

- **GSAP — custom "no charge" licence, NOT MIT/OSI open source.**
  Since the Webflow acquisition the whole toolset (including the
  former Club plugins) is free, including commercial use — but it
  ships under GreenSock's own standard licence, not a permissive
  open-source one. Fine to use; flagged so nobody calls it MIT.
- **Remotion — custom licence, NOT open source.** Free for
  individuals and small teams; a **company licence is required in
  some cases** (their LICENSE/README say so explicitly). Check
  Jarvis's shipping shape against their terms before Remotion
  renders anything commercial.
- **Rive authoring caveat (not the runtime):** the runtime is MIT,
  but `.riv` files are authored in Rive's editor — free exports
  carry a Rive splash screen; paid plans remove it.
- Everything else in the table is MIT or Apache-2.0 — permissive,
  no flags.

## The stack, by job

- **Orb** → Three.js (custom shader sphere, dual AnalyserNodes) +
  tsParticles atmosphere if the halo wants company.
- **Widget motion** → Anime.js (Kevin's pick). Motion only if a
  React shell is chosen for a surface.
- **Pop-up transitions / slideshow choreography** → Anime.js first;
  GSAP timelines if a sequence outgrows it.
- **Widget shells + behaviour** → shadcn/ui components on Radix
  Primitives (accessible popovers/dialogs), styled to Jarvis.
- **Accents** → Lottie micro-animations; Rive where a graphic must
  react to live state.
- **Charts in widgets** → Lightweight Charts (light) / ECharts
  (heavy dashboards).
- **Slideshow → video export** → Remotion, licence-checked first.

Nothing here is installed. When the renderer build starts, each
layer gets vendored deliberately, one at a time, against this doc.
