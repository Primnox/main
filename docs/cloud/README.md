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
| [MEMORY_ON_CLOUD_PC.md](MEMORY_ON_CLOUD_PC.md) | Memory on the cloud computer: SQLCipher, key only in RAM while unlocked, MCP access for the CLIs, sync, tests |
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
- **A cloud computer per user.** A small Linux machine on AWS EC2 in Mumbai
  that keeps the user's sessions running, can run several at once, and has the
  three coding CLIs installed. Each CLI runs on the user's own subscription.
- **Memory stays encrypted on the cloud computer.** SQLCipher, with the key
  sent from the user's device and held only in RAM while unlocked.

Bring-your-own-key stays available. The zero-knowledge path is not removed.

## Prompt for Claude Code

Open the repo in Claude Code and start with:

> Read `docs/cloud/README.md` and every file it links. Then follow
> `docs/cloud/RUNBOOK.md` one phase at a time. Before writing code for a phase,
> write its spec with `/spartan:spec`, then its plan with `/spartan:plan`. Stop
> at every step marked **YOU** and tell me exactly what to click. Never put
> the OpenRouter key, the token-signing key, the Supabase service key or the
> AWS access key anywhere inside a cloud computer image or instance
> (SECURITY.md §1). Never create an AWS NAT Gateway (COSTS.md §1). Never send
> a memory key or passphrase to any Primnox server (MEMORY_ON_CLOUD_PC.md).

## Decided on 2026-12-09

| # | Decision |
|---|---|
| D1 | Cloud computers on **AWS EC2, Mumbai (`ap-south-1`)**, `t4g.medium` (ARM; `t3.medium` if a CLI has no ARM build), 10 GB gp3 disk, paid from the $200 AWS credit during the test. Daytona is the fallback if EC2 setup takes too long |
| — | Database and auth: **Supabase Free** for the test, **Pro ($25/month)** at launch. Not RDS |
| — | Render keeps **no storage**: the server is stateless |
| — | Encryption: the existing Primnox vault and SQLCipher. **No KMS**; keys never reach a Primnox server |
| — | Memory on the cloud computer: **SQLCipher**, key only in the agent's RAM while unlocked (MEMORY_ON_CLOUD_PC.md) |
| — | Coding CLIs run on **each user's own subscription**; Primnox provides the machine, not the Claude, OpenAI or Google usage |

## Open decisions

| # | Question | Default if nobody decides |
|---|---|---|
| D2 | Limits per tester per 5 hours and per week | $0.25 per 5 h, $1.00 per week |
| D3 | Which models Jev may route to | 3 cheap models plus 1 strong one, chosen on OpenRouter |
| D4 | Domain layout | `api.<domain>` for the API, `relay.<domain>` for the relay, `app.<domain>` for the web app |
| D5 | Desktop remote control in the first test, or later | Later (phase 5, behind a flag) |
| D6 | ₹299 plan limits: cloud hours, model budget, disk | 20 h, $0.15/week, 10 GB (PAID_PLAN.md §2) |
| D7 | Should Primnox models be metered at all? Without the 5-hour and weekly limits, one heavy user can run up the OpenRouter bill | Keep the limits (USAGE_LIMITS.md) |
| D8 | How the desktop's key (PBKDF2 from the 12 words) and the web vault's DEK (Argon2id) meet for sync with the cloud computer | Settle in the phase 3 spec (MEMORY_ON_CLOUD_PC.md §5) |
| D9 | Remove the beta key escrow before the paid plan | Yes, required (MEMORY_ON_CLOUD_PC.md §7) |
