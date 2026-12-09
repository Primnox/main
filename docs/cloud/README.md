# Primnox Cloud — test build

**Status:** plan for a closed test. Nothing here is built yet.
**Owner:** Aniketh. **Written:** 2026-12-09.

This folder turns the hand-drawn cloud sketch into something Claude Code can
build step by step. Read the files in this order:

| File | What it covers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | The pieces (desktop, web, cloud computer, Jev, Primnox API, OpenRouter) and how a request flows |
| [SECURITY.md](SECURITY.md) | The one rule that keeps the Primnox API and keys safe, plus remote control of the desktop |
| [CODING_CLIS.md](CODING_CLIS.md) | Antigravity CLI, Claude Code and Codex inside the cloud computer, on the user's own accounts |
| [USAGE_LIMITS.md](USAGE_LIMITS.md) | The 5-hour and weekly limits: table, algorithm, API responses |
| [COSTS.md](COSTS.md) | What each piece costs, with sources, and three budget scenarios |
| [PAID_PLAN.md](PAID_PLAN.md) | The ₹299 plan: what it includes, whether it covers costs, the licensing line, shared context with the CLIs |
| [RUNBOOK.md](RUNBOOK.md) | The build order, phase by phase, with the account steps only you can do |

## What changes compared with the current web design

[`docs/ARCHITECTURE_WEB.md`](../ARCHITECTURE_WEB.md) is zero-knowledge: users
bring their own model keys and the server never sees prompts. This test adds
a second mode next to it:

- **Primnox-paid models.** One OpenRouter account, paid by Primnox, behind Jev,
  with per-user 5-hour and weekly limits.
- **Pass-through, not zero-knowledge.** Prompts travel through Jev and the
  Primnox API in plain text (over TLS) on their way to OpenRouter. They are
  **not stored** (see SECURITY.md §3). This must be disclosed to testers.
- **A cloud computer per user.** A small Linux machine that keeps the user's
  sessions running, can run several at once, and has the three coding CLIs
  installed.

Bring-your-own-key stays available. The zero-knowledge path is not removed.

## Prompt for Claude Code

Open the repo in Claude Code and start with:

> Read `docs/cloud/README.md` and every file it links. Then follow
> `docs/cloud/RUNBOOK.md` one phase at a time. Before writing code for a phase,
> write its spec with `/spartan:spec`, then its plan with `/spartan:plan`. Stop
> at every step marked **YOU** and tell me exactly what to click. Never put
> the OpenRouter key, the token-signing key or the Supabase service key
> anywhere inside a cloud computer image or sandbox (SECURITY.md §1).

## Open decisions

| # | Question | Default if nobody decides |
|---|---|---|
| D1 | Cloud computer provider: Fly Machines, Daytona or a Hetzner box | Daytona for the free-credit test, Fly Machines after (COSTS.md) |
| D2 | Limits per tester per 5 hours and per week | $0.25 per 5 h, $1.00 per week |
| D3 | Which models Jev may route to | 3 cheap models plus 1 strong one, chosen on OpenRouter |
| D4 | Domain layout | `api.<domain>` for the API, `app.<domain>` for the web app |
| D5 | Desktop remote control in the first test, or later | Later (phase 5, behind a flag) |
| D6 | ₹299 plan limits: cloud hours, model budget, disk | 20 h, $0.15/week, 5 GB (PAID_PLAN.md §2) |
