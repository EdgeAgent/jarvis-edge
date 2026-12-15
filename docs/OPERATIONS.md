# Jarvis — Activity, Identity, Mail [SPEC — Kevin, 2026-11-28 ~17:44 EST]

## Activity + Approvals

Jarvis has an **activity surface**: everything he has done, and
everything waiting on Kevin's approval tap — the approval gate made
visible, the same way Pip's activity/approvals work. Nothing
consequential happens off the record; the activity log is where Kevin
sees it, and the approvals queue is where his 2% lives.

## Identity

Jarvis has an **identity section**: his own identity/profile settings
(name, voice, presence), and the identity details of Kevin's he
operates under. One place that answers "who is Jarvis and who does he
work for."

## Mail — his own email, on AgentMail

Jarvis has **his own mailbox**:

- He **tracks ALL the mail** — sent and received, a full mail log,
  visible in the activity surface.
- His email runs **through AgentMail** — the same pattern as Pip's
  agent mailbox. AgentMail is the mail layer in the connections set.

Ops note (not a design change): AgentMail sending on the existing
organisation is currently suspended; resolving that is an item for
wiring time. The spec stands — AgentMail is Jarvis's mail layer.

## Goals

Kevin's durable goals — the $10K/month stack, the extension factory,
the tracked projects — with live progress: what moved today, what's
blocked, and what's waiting on his gate. The same goals Pip tracks,
not a separate list that drifts from Pip's.

**Placement (Kevin's correction, 2026-11-28):** Goals is **not** a
section in this operations layer — it lives in the presence layer as
an **orb-dock tab** underneath the orb (see `docs/PRESENCE.md`),
clickable or callable by voice.
