# Jarvis — The Crew [SPEC — Kevin, 2026-11-28 ~17:46 EST]

Kevin's words: "It's gonna have sub-agents and agents and stuff too.
I'm gonna be able to have a whole crew if I want. If I be like, yo,
pull up the crew, I have a whole list of the crew."

## The reference model: Agency Agents

Kevin's direction (~17:47 EST): "Go look up Agency Agents on
GitHub" — model the crew on it. Verified 2026-11-28:

- **Repo:** `msitarzewski/agency-agents` —
  https://github.com/msitarzewski/agency-agents
- **Scale:** ~170,900 stars / ~27,800 forks, **MIT licence**,
  created Oct 2025, no tagged releases. **230+ agents** (README's
  own count) across **18 divisions**.
- **What it actually is:** not a framework or runtime — a library of
  plain Markdown persona files. Each agent is ONE `.md` file in a
  division folder (`engineering/`, `marketing/`, `security/`, …),
  installed by copying files into an assistant's agents directory,
  or via its install script / desktop app, which convert the same
  files for 15+ tools (Claude Code is the canonical format).

## The import — Kevin's decision: "We want them all, bro"

Later in the same call (~17:48 EST) Kevin superseded the
pattern-only plan: **import the ENTIRE Agency Agents roster as
Jarvis's crew backbone** — every agent, every division, not a
curated subset.

- **Licence check (done first, as ordered): MIT.** The repo is
  MIT-licensed (LICENSE file in-repo; README: "Use freely,
  commercially or personally"). MIT permits vendoring the persona
  files as-is, provided the copyright notice and licence text are
  preserved.
- **Route taken: VENDOR AS-IS, with attribution** — the licence
  allows it, so the personas do NOT need rewriting in our own
  words. The vendored tree carries the upstream LICENSE plus an
  attribution note naming `msitarzewski/agency-agents` as the
  source.
- **Planned layout:** `crew/agency/<division>/*.md` (18 divisions,
  230+ agents per the README count), indexed alongside Kevin's own
  crews in the one registry (below).
- **STATUS — IMPORT PAUSED AT THE COPY STEP (2026-11-28):** the
  cloned source tree failed an automated execution-risk check, so
  its files were NOT copied into this repo. Reading the files as
  text is fine; copying/processing them is on hold until Kevin
  explicitly says go ahead on processing that clone. The licence,
  route, layout and registry design are all settled — the moment
  Kevin approves, the import is a mechanical copy + registry build.

### The pattern the roster follows

1. **One file per agent.** YAML frontmatter — `name`,
   `description`, `color`, `emoji`, `vibe` — then a body with fixed
   sections: Identity & Memory · Core Mission · Critical Rules ·
   Technical Deliverables (with examples) · Workflow Process ·
   Deliverable Template · Communication Style · Success Metrics.
   The frontmatter is what a roster list renders; the body is what
   the agent runs on.
2. **Divisions, not a flat list.** Agents live in named divisions
   (Engineering, Design, Marketing, Security, Testing, Support,
   Specialized…), each with a one-line charter. Browsing is
   division → roster table (Agent | Specialty | When to Use) →
   agent.
3. **A machine-readable index.** The repo keeps `divisions.json` /
   `tools.json` at the root so scripts and the app can enumerate the
   roster without parsing prose. Jarvis keeps the equivalent: one
   roster index the pop-up and the voice layer both read.
4. **Invoke by name.** Users activate an agent by naming it
   ("Use the Frontend Developer agent to…"), or by slug on the CLI.
   Pre-built **runbooks** group agents into teams for a scenario
   (e.g. "Startup MVP") so a whole team installs/summons as listed.
5. **Install only the divisions you need** — subsets over bulk,
   because runtimes have registration limits and context is finite.

**Honest limit of the reference:** its agents are personas and
checklists — prompts, not capabilities. They add no tools,
permissions, or integrations. Jarvis keeps the persona format but
wires real tools behind each agent (see Differentiators).

## Jarvis commands a crew

Jarvis coordinates a **crew of agents and sub-agents** — the pattern
Kevin already runs: the Company OS executives, the Bug Exterminator
crew, agent-tree workers. Jarvis spawns, assigns and coordinates
them; work fans out through the crew instead of Jarvis doing
everything serially.

## Containment law — the roster is the container

**Hard rule (Kevin, 2026-11-28): crew agents are CONTAINED in the
roster. No free-roaming agents.**

- An agent **does nothing** until Jarvis — at Kevin's direction —
  pulls it off the roster and assigns it a **specific job**.
- Each agent runs **inside its container**: its own role scope, its
  own permissions. No wandering into other agents' lanes, no
  self-assigning work, no acting outside the assignment.
- **When the job is done, the agent goes back to the roster.**
  Assignment is a loan, not a release.
- Anything consequential an assigned agent touches still passes
  the **approval gate** — containment narrows what an agent may do;
  the gate decides what actually happens.
- **Registry design reflects the law:** every registry entry
  carries the agent's **scope and permissions** as data, and an
  agent's status is one of `on-roster` (contained, idle by rule) or
  `assigned` (with the job, its scope, and who assigned it).
  **Activation is assignment-only** — there is no state in which an
  agent is active without a current assignment on record.

## The Jarvis roster (Agency Agents model, our agents)

- The roster follows the reference format: **one file per agent,
  frontmatter + fixed body sections**, organised into **divisions**.
  Jarvis's starting divisions map the crews Kevin already has:
  - **Executive** — the Company OS C-Suite (Atlas, Maya, Derek,
    Priya, Tom, Ingrid) as named roster agents.
  - **Security** — the Bug Exterminator crew (Dex, Petra, the
    per-class hunters) under their existing scope rules.
  - **Build** — engineering specialists for Jarvis's own build work.
  - **Research** — search / public-records / scraping specialists
    behind the research-reach capabilities.
  - **Ops** — scheduling, mail, and daily-run specialists.
  - New specialists are added the same way: one file, one division,
    listed in the roster index. A generated-on-the-fly helper that
    proves itself repeatedly can be promoted to a standing roster
    agent (same rule as generated widgets, see `docs/PRESENCE.md`).
- **Runbooks:** pre-built teams for Kevin's recurring scenarios
  (morning sweep, lead-pack run, hunt day) — a named roster Kevin
  summons as a unit instead of picking agents one by one.

## "Pull up the crew"

The **crew roster** is a presence-layer pop-up (see
`docs/PRESENCE.md`), callable by voice or from the orb dock:

- The whole list, **by division**: who's on the crew, each one's
  role, specialty, and when-to-use — the roster-table view from the
  reference model.
- **Live status the reference doesn't have:** who's **running
  right now and on what**, and who's idle.
- Tapping/calling an agent opens its card (frontmatter + mission +
  deliverables) — and can assign it work on the spot.
- Summoned and dismissed like every other widget — appears when
  asked, gone when told.

## Directing the crew

Kevin directs the crew **through Jarvis** — "put the research crew
on this," "get the Frontend specialist on this page" — and Jarvis
delegates: picks the agents (by name, division, or runbook),
assigns the work, collects the results, and reports back.

## Differentiators — where Jarvis is not just the reference

- **The gate applies to crew work.** Anything consequential a crew
  agent touches goes through the approval gate exactly as if Jarvis
  did it himself; crew membership grants no extra permission.
- **Voice-callable end to end.** The roster, an agent card, a
  runbook, and an assignment are all summonable and directable by
  voice — the reference model is keyboard-and-CLI only.
- **Real tools behind the personas.** A Jarvis roster file names
  the tools/connections that agent may use (subject to the gate);
  a persona with no wired tools is labelled as such, never passed
  off as a capability.
- **Live roster.** Running/idle state comes from Jarvis's actual
  activity surface (see `docs/OPERATIONS.md`), not a static list.
