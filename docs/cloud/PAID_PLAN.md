# The ₹299 plan

Proposed 2026-12-09: a user who pays ₹299 a month can use Primnox's own models
**and** run Antigravity CLI, Claude Code, Codex or other coding CLIs inside
their Primnox cloud computer, with sync and shared context between all of them.

## §1 What ₹299 pays for (and what it must not pay for)

| Included in ₹299 | Not included, the user brings their own |
|---|---|
| The cloud computer (hours and disk, §3) | Claude Code usage: the user's own Claude subscription or Anthropic API key |
| Sync of sessions, files and memory across desktop, web and cloud | Codex usage: the user's own ChatGPT or OpenAI account |
| Shared context: the CLIs can read and write Primnox memory (§4) | Antigravity usage: the user's own Google account or Gemini key |
| A monthly allowance of Primnox models through Jev, with 5-hour and weekly limits | |

**Why this split is required, not optional.** Paying Primnox does not make it
legal for Primnox to provide Claude usage. Anthropic's terms for products that
host Claude Code say the product may not pay for, resell or intermediate Claude
usage on its users' behalf; each user must sign in with their own Anthropic API
key or Claude plan, billed to them directly
([Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)).
So ₹299 buys Primnox's own service; it never buys Claude, OpenAI or Google
usage. Check Google's and OpenAI's terms for the same point before launch.

Wording for the pricing page:

> **₹299/month.** Your Primnox cloud computer, sync across all your devices,
> shared memory for every tool, and Primnox models included.
> Works with Claude Code, Codex and Antigravity CLI: sign in with your own
> account for each.

Plain text only. No Claude, Anthropic, OpenAI or Google logos, and nothing that
suggests they partner with or endorse Primnox.

## §2 Does ₹299 cover the cost?

Exchange rate about ₹95–96 per US dollar in December 2026 (Wise, Policybazaar).

| | Per user per month |
|---|---|
| Price | ₹299 ≈ $3.13 |
| Less GST if it applies (18%, confirm with a CA) | ≈ $2.65 |
| Less payment gateway fee (≈2–3%, confirm with the gateway) | **≈ $2.58 to spend** |

Cost per paying user (prices from COSTS.md):

| Item | Assumption | Cost |
|---|---|---|
| Cloud computer running | 20 h at ≈ $0.035/h (Fly, 2 vCPU / 4 GB) | $0.70 |
| Cloud computer disk | 5 GB stopped at $0.15/GB | $0.75 |
| Primnox models | $0.15/week limit, fully used, + 5.5% OpenRouter fee | $0.69 |
| Share of Render + Supabase ($50/month) | at 200 paying users | $0.25 |
| **Total** | | **$2.39** |

That leaves about $0.19 per user, which is only safe if the included amounts
are hard limits. The CLIs themselves cost Primnox nothing in model fees (users
pay their own accounts); the risk is **machine hours**, because coding agents
run long.

So the ₹299 plan needs:

- **20 cloud-computer hours a month included**, auto-stop after 15 idle minutes,
  then either stop or sell hour packs (for example ₹99 for 20 more hours).
- **Primnox model limit of $0.15/week**, in the same 5-hour and weekly system
  (USAGE_LIMITS.md, a `plan = 'p299'` row).
- **5 GB disk**, more as a paid add-on.

If those limits feel too tight in the test, the honest options are a higher
price (₹499 roughly doubles the room) or a smaller Primnox-model allowance.
Decide after the closed test with real usage numbers (RUNBOOK phase 6).

## §3 Plan limits as data

```sql
insert into plan_limits (plan, window_5h_usd, weekly_usd) values ('p299', 0.05, 0.15);
-- add to plan_limits in the spec phase:
--   compute_hours_month numeric, disk_gb integer
```

The orchestrator counts running hours per user per calendar month (UTC) and
stops the cloud computer at the cap, with a warning at 80%.

## §4 Shared context between Primnox and the CLIs

Goal: whatever the user tells Primnox, and whatever they did in Claude Code,
Codex or Antigravity, is available to the next tool they open.

**How (no credentials involved):**

1. **Primnox context server (MCP).** The Primnox agent runs a local MCP server
   inside the cloud computer with tools such as `memory.search`, `memory.add`,
   `session.summary` and `files.recent`. Each CLI is configured, through its own
   settings file, to use it. The CLIs then read and write Primnox memory as an
   ordinary tool. It runs inside the user's own machine and talks to the
   Primnox API with the workspace token, so the token rules (SECURITY.md §2) apply.
2. **Context files in each session folder.** The agent writes a short,
   up-to-date `AGENTS.md` (read by Codex), `CLAUDE.md` (Claude Code) and
   `GEMINI.md` (Antigravity; confirm the file name it reads) with the project
   summary and pointers to the MCP tools.
3. **Session sync.** Session folders, and with the user's opt-in the CLIs' own
   conversation logs, sync to the user's other devices through the existing
   encrypted sync. Never the CLIs' login files (`~/.claude`, `~/.codex`,
   `~/.gemini` credentials), which stay on the cloud computer's disk only
   (CODING_CLIS.md §5).

**Privacy point to disclose:** when a CLI reads Primnox memory, that memory is
sent to that CLI's vendor (Anthropic, OpenAI or Google) under the user's own
account and that vendor's terms. Ask once per tool: "Let Claude Code read your
Primnox memory?" and allow a per-tool off switch. Memories marked private never
go through the MCP server.

## §5 Tests

| Test | Pass when |
|---|---|
| Plan limits | A `p299` user hits the model limit and the 20-hour cap; both stop cleanly with a clear message |
| Shared context | A fact added in Primnox chat is found by `memory.search` from Claude Code, Codex and Antigravity |
| Write-back | A note added from a CLI through `memory.add` appears in Primnox on desktop and web |
| Opt-out | With Claude Code's memory access off, its MCP calls are refused |
| No credential sync | After sync, no CLI login file exists on any other device or in any Primnox storage |
