# Jarvis — Connections [SPEC — Kevin, 2026-11-28 ~17:43 EST]

Kevin's words: "We need all the connections to socials and
everything. Make it so you can either sign in like you, or have that
API box."

## The connections layer

Jarvis carries a **connections layer** mirroring Pip's connector set:
the socials and the rest of Kevin's stack — Facebook, Instagram,
YouTube, Gmail, Calendar, GitHub, Cloudflare, and the others Pip
already works through.

## Every service: one connect card, two routes

Each service gets a connect card with **two ways in**:

1. **Sign in** — the normal account sign-in / OAuth flow, in a real
   browser window, the way Pip connects accounts.
2. **The API box** — a secure key-entry field for an API key or
   token. Keys are entered **only in the box** (the Secure Vault
   pattern): never typed in chat, never stored in plain files.

## After connecting

Once a service is connected either way, Jarvis can use it through the
orb and widgets **without Kevin re-doing the connection**. Connections
persist across sessions; a service that loses access says so on its
card and offers the same two routes again.

Consequential actions through any connection still pass the approval
gate — a connection grants capability, not blanket permission.
