# Runbook: building the cloud test

Work through the phases in order. Each phase ends with a check that must pass
before the next one starts. Steps marked **YOU** need Aniketh in a browser
(accounts, payments, DNS); Claude Code should stop there and say exactly what
to click and which value to bring back.

House rules still apply: spec before code (`/spartan:spec`, `/spartan:plan`),
tests first, all timestamps UTC, nothing that touches money or secrets
without asking.

---

## Phase 0: accounts and settings (YOU, about 1 hour)

| # | Step | Bring back |
|---|---|---|
| 0.1 | **YOU** Supabase: create a project (Free). Enable Auth with email and GitHub | Project URL, anon key, JWKS URL, `DATABASE_URL` |
| 0.2 | **YOU** Render: create a web service from `web/server` (Free to start) | Service URL |
| 0.3 | **YOU** OpenRouter: create an account and an API key with a **credit limit**. In Privacy settings: Zero Data Retention **on** (exclude Safety Retention), training **opt-out**, input/output logging **off** | Key (goes straight into Render secrets, never into chat or git) |
| 0.4 | **YOU** Sandbox provider (decision D1): Daytona account for the free-credit test | API key (Render secret) |
| 0.5 | **YOU** Anthropic Console: accept the Commercial Terms (needed to host Claude Code, CODING_CLIS.md §4). Read Google's and OpenAI's terms for hosted Antigravity and Codex | Done / not done |
| 0.6 | **YOU** Registrar: confirm you can edit DNS for the domain | Registrar name |

Check: every secret is in Render's environment settings, none in the repo
(`git grep` for each key prefix returns nothing).

## Phase 1: Primnox API + Jev on Render

Code lives in `web/server` (TypeScript, already deployed shape).

1. Migration `web/supabase/migrations/0002_cloud.sql`: `plan_limits`,
   `user_plans`, `usage_events` (USAGE_LIMITS.md), plus `workspaces`
   (`id`, `user_id`, `provider`, `provider_ref`, `status`, `created_at`,
   `updated_at`, `revoked_at`, `deleted_at`). Apply it to the Supabase project.
2. Config: add to `server/src/config.ts` and `.env.example` (names only, no values):
   `OPENROUTER_API_KEY`, `WORKSPACE_TOKEN_PRIVATE_KEY`, `WORKSPACE_TOKEN_PUBLIC_KEY`,
   `SANDBOX_PROVIDER`, `SANDBOX_API_KEY`, `JEV_MAX_OUTPUT_TOKENS`, `JEV_MODELS`
   (alias → model id → prices).
3. Routes:
   - `POST /v1/workspaces` (user JWT) create or wake the user's cloud computer
   - `POST /v1/workspaces/token` (workspace token) refresh, 15-minute expiry
   - `POST /v1/jev/chat` (workspace token) limits → forward → settle
   - `GET /v1/usage` (user JWT) the user's own 5-hour and weekly totals
4. Tests first for: token issue/verify/expiry/revoke, limit check incl. the
   20-parallel-request race, reservation cleanup, error mapping that never
   leaks upstream text, and "no prompt text in logs".

Check: deployed on Render; `curl` with a test workspace token gets a streamed
reply from a cheap model; the usage row appears with cost; a second request
over the budget gets `429 LIMIT_5H`.

## Phase 2: link the domain

1. **YOU** Render → service → Settings → Custom Domains → add `api.<domain>`.
   Render shows the DNS record to create.
2. **YOU** At the registrar, create that record (normally a CNAME from `api`
   to the Render hostname). Wait for Render to show the certificate as issued.
3. Update `CLIENT_ORIGIN` / CORS to the web app's origin. When the web app
   moves to `app.<domain>`, repeat steps 1–2 for it on its host.
4. Update the pinger's `RENDER_HEALTH_URL` to `https://api.<domain>/health`.

Check: `https://api.<domain>/health` answers over HTTPS with a valid certificate.

## Phase 3: the cloud computer

1. Image: Dockerfile per CODING_CLIS.md §6 (Ubuntu 24.04, the three official
   CLIs pinned, `primnox-agent` as its own Unix user). No secrets in the build
   context; CI runs a secret scanner on it.
2. `primnox-agent`: gets a bootstrap workspace token at start, refreshes it,
   runs sessions under `~/sessions/<id>`, reports session status to the API,
   and is the only process that ever holds the workspace token.
3. Orchestrator in `web/server`: create / start / stop / delete per user
   through the provider's API; auto-stop after 15 minutes idle; persistent disk.
4. Egress rules: block metadata addresses and private ranges (SECURITY.md §4).

Check: SECURITY.md §6 tests all pass, and CODING_CLIS.md §7 tests pass,
including a real sign-in to each CLI from a phone.

## Phase 4: web app on cloud sessions

1. Sign in → "Open my cloud computer" → list of sessions → open one.
2. Several sessions running at once; closing the tab leaves them running.
3. Usage meter (from `GET /v1/usage`) with the reset time shown in local time.
4. Plain disclosure on first use: "Prompts to Primnox models pass through our
   servers to the model provider. We don't store them. Coding CLIs use your own
   accounts."

Check: two testers, three parallel sessions each, one day of real use, limits
behave, nobody can see anyone else's sessions.

## Phase 5: desktop ↔ cloud link (behind a flag, after the test is stable)

Build SECURITY.md §5 exactly: outbound-only relay, pairing code, X25519 +
AES-256-GCM end to end, approval per session, capability list off by default,
kill switch, audit log. Red-team it before any tester enables the flag.

## Phase 6: closed test

1. Invite up to 10 testers. Set `plan_limits` for `tester`.
2. Watch the admin view daily; adjust limits from real data.
3. After one week: write `docs/cloud/TEST_REPORT.md` with spend, usage
   patterns, failures and what to change before launch.
