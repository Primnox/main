# Architecture

From the hand sketch (2026-12-09), cleaned up.

```
 ┌──────────┐   outbound link    ┌──────────────────────────┐        ┌─────────┐
 │ Desktop  │◄══════════════════►│  Cloud computer (1/user) │◄───────│ Web app │
 │  app     │  (E2E encrypted)   │  sessions · CLIs · agent │        │         │
 └──────────┘                    └────────────┬─────────────┘        └─────────┘
                                              │ workspace token (short-lived)
                                              ▼
                               ┌────────────────────────────────┐
  Render  ──────────────────►  │  Jev  (model router)           │
                               │  Primnox API (auth · limits)   │
                               └───────────────┬────────────────┘
                                               │ OpenRouter key (server only)
                                               ▼
                                     ┌───────────────────┐
                                     │ OpenRouter (1 acct)│ ── Zero Data Retention on
                                     └───────────────────┘
  Supabase: auth, devices, workspaces, usage numbers, wrapped (encrypted) keys
            (no prompts, no replies, no readable memory)
  Cloud computers: AWS EC2, Mumbai (ap-south-1), one t4g.medium + 10 GB disk per user
```

## Components

| Component | Where it runs | What it does | What it holds |
|---|---|---|---|
| Desktop app | User's PC (Tauri) | Normal Primnox; optionally linked to the cloud computer | Vault, device key in the OS keychain |
| Web app | Static host (GitHub Pages now, `app.<domain>` later) | Opens the user's cloud sessions from any browser | Nothing long-lived |
| Cloud computer | AWS EC2 in `ap-south-1`, one instance per user (D1) | Runs sessions in parallel, hosts the coding CLIs, keeps work alive when the PC is off | The user's files, the user's own CLI logins, and `memory.db` (SQLCipher). **No Primnox secrets** |
| Primnox agent | Inside the cloud computer, as its own Unix user | Talks to Jev with the workspace token; runs sessions; dials out to the relay; links to the desktop; serves memory to the CLIs over MCP | A workspace token that expires in 15 minutes; the SQLCipher key in RAM while unlocked (MEMORY_ON_CLOUD_PC.md) |
| Primnox API | Render, inside `web/server` | Signs in users, issues workspace tokens, checks limits, records usage numbers | Token-signing key, Supabase service key (Render secrets) |
| Jev | Render, a module in `web/server` for the test | Picks the model for each request and forwards it to OpenRouter | OpenRouter key (Render secret) |
| OpenRouter | External | Runs the models | One Primnox account with ZDR, training opt-out and logging off |
| Supabase | External | Auth, tables for devices, workspaces, usage | Numbers only, never prompt text |

For the test, Jev and the Primnox API live in the existing Render service
(`web/server`). Split them later only if one starts to need its own scaling.

## Request flow: a chat turn from a cloud session

1. The Primnox agent in the cloud computer sends `POST /v1/jev/chat` to
   `api.<domain>` with its workspace token.
2. Primnox API verifies the token (signature, expiry, not revoked, workspace
   belongs to the user).
3. It checks the 5-hour and weekly limits and reserves the estimated cost
   (USAGE_LIMITS.md). Over the limit returns `429` with the reset time.
4. Jev maps the requested model alias (for example `fast`, `smart`) to an
   allowed OpenRouter model id and forwards the request with the server-held key.
5. The reply streams back. Jev strips upstream headers and never echoes the key,
   the model's provider routing or any server config.
6. The API records the actual cost from OpenRouter's usage numbers and settles
   the reservation. The prompt and reply are not written anywhere.

## Request flow: web app opens a session

1. User signs in on the web app (Supabase Auth).
2. Web app asks the Primnox API to start or wake the user's cloud computer.
3. The API calls EC2 (`StartInstances`, about 30 seconds to boot). The agent
   dials out to the relay; the web app connects to it through the relay,
   end-to-end encrypted.
4. The user types their passphrase in the web app to unlock memory
   (MEMORY_ON_CLOUD_PC.md §2).
5. Sessions keep running when the tab closes; the next visit lists them.

## Request flow: desktop and cloud computer (phase 5)

The desktop opens an **outbound** encrypted connection to a relay on Render; it
never listens on an open port. Pairing, approval and the key exchange are in
SECURITY.md §5. Only then can the cloud computer read or run anything on the PC,
and only what the user approved.

## Multiple sessions at once

Each session is a process group inside the cloud computer with its own working
folder (`~/sessions/<session_id>`). The agent tracks them and reports their state
to the API, which stores session metadata (id, title, status, timestamps) and
no content. Limits apply per **user**, not per session, so ten parallel sessions
share one budget.

## The Jev contract

```
POST /v1/jev/chat
Authorization: Bearer <workspace token>
{ "model": "fast" | "smart" | "<allowed alias>",
  "messages": [...],            // OpenAI-style
  "max_tokens": <= JEV_MAX_OUTPUT_TOKENS,
  "stream": true }

→ 200 text/event-stream (OpenAI-style chunks, upstream headers removed)
→ 401 { "error": { "code": "TOKEN_INVALID" } }
→ 403 { "error": { "code": "MODEL_NOT_ALLOWED" } }
→ 429 { "error": { "code": "LIMIT_5H" | "LIMIT_WEEK", "resets_at": "<ISO 8601 UTC>" } }
→ 502 { "error": { "code": "UPSTREAM_FAILED" } }   // never the upstream body
```

The model alias table lives in server config, not in the client, so the list of
real model ids and their prices is never sent to a cloud computer.
