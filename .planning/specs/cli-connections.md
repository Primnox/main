# Spec: Connect Claude Code, Codex and Antigravity

**Created**: 2026-12-09
**Status**: draft
**Author**: Aniketh Pani
**Epic**: none

> A user connects the AI subscription they already pay for (Claude, ChatGPT or Google) by clicking **Connect** in Primnox. Primnox finds the vendor's CLI on the computer, gets them signed in, starts the bridge itself, and switches chat to it. Nobody types a base URL, pastes a key or runs a script.

---

## Problem

Today the only CLI connection is "Claude Code (local)". It works only if the user starts `backend/claude_code_bridge.py` by hand. When it fails, the app says "Couldn't reach the model provider" and nothing more. On 9 Dec 2026 the real cause was "payment past due" on the Claude account, visible only in the bridge's log. Codex and Antigravity can't be connected at all. Every other option means typing a base URL and a key into a form built for developers.

## Goal

From a fresh install with one of the three CLIs installed and signed in, a user goes from Settings to a working chat reply in **under 60 seconds and at most 3 clicks**. Every failure says what's wrong and what to do (install, sign in, renew, wait for a limit), in plain words.

## User stories

- As a student who pays for ChatGPT Plus, I click **Connect** on Codex, sign in once in the browser, and chat in Primnox with my subscription.
- As a Claude Pro user whose payment failed, I see "Claude says your payment is past due" with a link to fix it, not "Couldn't reach the model provider".
- As a user without the CLI, I see one command to copy (or a button that runs it in a terminal), and Primnox notices on its own when it's installed.
- As the developer, I never start the bridge by hand again.

## Requirements

### Must have

1. **A "Your AI subscriptions" section** at the top of Settings → Models, with three cards: Claude Code, Codex, Antigravity. Each card shows exactly one state and one main button:

   | State | How it's detected | Main button |
   |---|---|---|
   | Not installed | CLI not found on PATH or in its usual install folder | **Install**: shows the command with Copy, plus "Run in a terminal" |
   | Needs sign-in | Found, but the status check says signed out | **Sign in**: opens a terminal window running the CLI's login |
   | Ready | Found and signed in | **Use**: makes it the active model |
   | In use | It's the active profile | Model dropdown, **Disconnect** |
   | Problem | The last probe failed for a known reason | The reason in plain words, plus a fix button or link |

2. **Detection per CLI**, run when the section opens and on **Check again**:

   | | Claude Code | Codex | Antigravity |
   |---|---|---|---|
   | Find | `claude` on PATH, else `~/.local/bin/claude(.exe)` | `codex` on PATH | `agy` on PATH, else `%LOCALAPPDATA%\agy\bin\agy.exe` |
   | Signed in? | `claude auth status --json` → `loggedIn` (also `subscriptionType`) | `codex login status`, exit code 0 means signed in | No status command. Infer from the first probe: "authentication required" means signed out |
   | Sign in | `claude auth login` | `codex login` (opens the browser itself) | `agy` (interactive: pick Google sign-in, then `/exit`) |
   | Install command | Anthropic's documented installer | `npm i -g @openai/codex` (**confirm in the plan**) | `irm https://antigravity.google/cli/install.ps1 \| iex` |

3. **Sign-in in a terminal.** Logins are interactive (browser, sometimes a code to paste), so Primnox opens a new console window running the login command. Then it checks status every 3 s for up to 5 minutes and flips the card to Ready on its own. Closing the window early leaves the card at Needs sign-in, with no error.

4. **One bridge for all three, started by Primnox.** Extend `claude_code_bridge.py` into a CLI bridge serving OpenAI-compatible `/v1/chat/completions` under a path per CLI (`/claude/v1`, `/codex/v1`, `/agy/v1`). The backend starts it when a CLI profile becomes active or **Use** is clicked, restarts it if it dies, and reports it in Mission Control. The user never runs it.

5. **Headless calls per CLI**, keeping the bridge's current rules: the prompt never goes on the command line (Windows has a 32K limit), the CLI's own tools stay off, and the bridge strips the parent session's `CLAUDE*`/`ANTHROPIC*` env vars.

   | | Claude Code | Codex | Antigravity |
   |---|---|---|---|
   | Call | `claude -p --model M --output-format json --tools "" --system-prompt-file F`, prompt on stdin (as today) | `codex exec - --json -m M --sandbox read-only --skip-git-repo-check --ephemeral`, prompt on stdin | `agy -p --output-format stream-json --input-format stream-json --model M`, prompt as a stream-json `user` event on stdin |
   | System prompt | `--system-prompt-file` | No flag: sent at the top of the prompt | No flag: sent at the top of the prompt |
   | Final text | JSON `result` | Last `item.completed` with `type: agent_message`, field `text` | `result` event, `response` |
   | Keep its tools off | `--tools ""` | Read-only sandbox, run in an **empty temporary folder** | Pin a mode that can't edit (**confirm the `--mode` value in the plan**), run in an empty temporary folder, **never** `--dangerously-skip-permissions` |

   Tool calls stay emulated as today: Primnox's tools are described in the prompt and `<tool_call>` replies are parsed.

6. **Catalogue entries.** `providers.json` gets "Codex" and "Antigravity" next to "Claude Code", all `kind: gateway`, so the **Privacy Mirror still scrubs every turn** before it reaches the vendor. Model lists come from the CLI where it offers one (`agy models`), otherwise a short shipped list.

7. **Errors in plain words.** The bridge sorts CLI failures into: `not_installed`, `signed_out`, `billing` (for example "payment past due"), `usage_limit` (with the reset time when given), `model_unavailable`, `cli_too_old` (unknown flag), `timeout`, `unknown`. The kind and a short message go back to the backend, and the chat error and the card show them. A `billing` failure links to the vendor's billing page.

8. **A check on Use.** Clicking **Use** sends one tiny prompt ("Reply with OK") through the bridge. That catches "signed in but can't reply" (the 9 Dec case) before the user's first real message.

9. **Each card says whose subscription it uses**: "Uses your own Claude subscription. Its limits apply." The same for ChatGPT and Google.

### Nice to have

- Show a reply as it streams, using `stream-json` from Claude and Antigravity, instead of the whole reply at once.
- A **Connect a subscription…** item in the chat model picker, and on the home screen when no model works.
- Show plan and limits (Claude's `subscriptionType`, any reset time the CLI reports) on the card.
- Terminal launch on macOS and Linux.

### Out of scope

- Sign in with OpenRouter, the paste-a-key redesign, the "Primnox plan" slot. These get separate specs.
- Using the CLIs as **coding agents** in the Code tab. Here they only answer chat, with their tools off.
- Installing CLIs silently. Primnox shows the command, or runs it in a visible terminal the user started.
- Gemini CLI, Cursor and other CLIs.
- Storing any vendor credential in Primnox. Each CLI keeps its own login.

## Data model

No database changes. CLI profiles are ordinary model profiles in the existing settings store (`settings/models.py`), with no key in the keyring. The bridge's port and process state live in memory and Mission Control.

## API changes

Existing style in `app.py` (`/models/...`, JSON snake_case):

| Method and path | Does |
|---|---|
| `GET /models/clis` | Detection for all three CLIs |
| `POST /models/clis/{cli}/sign-in` | Opens the login terminal and starts status polling |
| `POST /models/clis/{cli}/install` | Opens a terminal running the install command (only when the user clicks) |
| `POST /models/clis/{cli}/use` | Starts the bridge, creates or activates the profile, runs the OK check |
| `POST /models/clis/{cli}/disconnect` | Removes the profile. Doesn't log out of the CLI |

`GET /models/clis` response:

```json
{
  "clis": [
    {"id": "claude", "name": "Claude Code", "state": "in_use", "version": "2.1.337",
     "plan": "pro", "model": "sonnet", "models": ["sonnet", "opus", "haiku"],
     "problem": null},
    {"id": "codex", "name": "Codex", "state": "not_installed",
     "install_command": "npm i -g @openai/codex", "problem": null},
    {"id": "agy", "name": "Antigravity", "state": "problem",
     "problem": {"kind": "signed_out", "message": "Sign in to Antigravity to use it."}}
  ],
  "bridge": {"running": true, "port": 4119}
}
```

`state` is one of `not_installed`, `needs_sign_in`, `signing_in`, `ready`, `in_use`, `problem`.

## UI changes

- New `frontend/src/app/settings/CliConnectionsSection.tsx`, placed at the top of the Models tab above `ProvidersSection`. One card per CLI as in the state table, a **Check again** button, and the `signing_in` state with a spinner ("Finish signing in in the window that opened").
- `ProvidersSection` keeps showing all profiles. The CLI profiles get a "subscription" badge.
- A chat error caused by a CLI shows the problem's plain message and a **Fix** button that opens the card.
- The API client follows the frontend rules: `keysToSnake` on requests, `keysToCamel` on responses, and `error.message` from the backend shown, not the axios text.

## Edge cases

1. **Signed in but can't reply** (payment past due, account suspended): the status says signed in. The OK check on Use catches it and shows `billing` with the billing link. A real turn that fails the same way shows the same message.
2. **Usage limit hit mid-conversation**: `usage_limit` with the reset time when the CLI gives one. Routing falls back to the next profile in the chain, as it does for any provider failure, and says so.
3. **CLI updated and a flag changed**: an unknown-flag error becomes `cli_too_old` / "unsupported version", naming the version Primnox was tested with. It's never a silent failure.
4. **The sign-in window is closed early, or signing in takes over 5 minutes**: the card goes back to Needs sign-in, with no error.
5. **Port 4119 is taken by another program**: the bridge picks a free port, and the profiles' base URL follows it.
6. **Antigravity has no status command**: the card shows Ready optimistically, and the OK check decides.
7. **Antigravity headless defaults to `auto` mode**, which could approve tool use: the bridge always pins a mode that can't edit and runs in an empty temporary folder. A test checks the command line never contains `--dangerously-skip-permissions`.
8. **Two chats send at once**: each turn is its own CLI process. Allow at most 2 at a time per CLI and queue the rest, to stay inside subscription rate limits.
9. **Incognito chat**: the vendor's CLI may keep its own session history. Codex runs `--ephemeral`. For the others, the card's privacy note says the vendor may keep it.
10. **The CLI is installed in a folder that isn't on PATH yet** (just installed, terminal not restarted): also look in the default install folders listed above.

## Testing criteria

Backend (pytest, `backend/tests/`), with no real CLI: `shutil.which` and the subprocess runner are faked.

- Detection: each CLI × {missing, signed out, signed in} gives the right `state`. Claude's `auth status --json` is parsed. Codex's exit code is read.
- Argument building: each CLI's command matches the table. The prompt is never in argv. `--dangerously-skip-permissions` never appears. The working folder is an empty temp folder for Codex and Antigravity.
- Output parsing: real recorded samples for each CLI (success, auth error, billing error, limit error) map to the right text or `problem.kind`.
- The 9 Dec case: `{"is_error": true, "result": "...payment is past due..."}` gives `billing`.
- Bridge supervisor: starts on Use, restarts after a crash, moves to a free port when 4119 is busy.
- Routes: each `/models/clis` endpoint, happy path plus an unknown `cli` (404).

Frontend (vitest): the card renders every state with the right main button. Sign-in polling flips to Ready. A problem shows its message and fix.

Manual, in the running app: connect Claude Code end to end on this laptop, and Codex and Antigravity once installed. Each one: a real chat reply, plus one forced failure.

## Dependencies

- The vendors' CLIs, installed and signed in by the user: Claude Code (2.1.x, here), Codex, Antigravity.
- The existing bridge (`backend/claude_code_bridge.py`), profiles and catalogue (`settings/models.py`, `settings/providers.json`), routing fallbacks, Privacy Mirror.
- To confirm in `/spartan:plan`: Codex's install command and status output; Antigravity's `--mode` values and whether a read-only mode exists (its CLI reference and permissions pages).

## Risks

- **Vendor terms.** Anthropic has said Claude subscription logins must not power third-party apps (Feb 2026), and later reports conflict. OpenAI's "Sign in with ChatGPT" for other apps is partner-only. Google's terms limit third-party software too. The user chose to build all three anyway (9 Dec 2026). Each card says it uses the user's own subscription. Check the terms again before a public release.
- **Flags change between CLI versions.** The parsers are pinned to tested versions, and edge case 3 covers the failure mode.
- **Speed.** Each turn starts a new CLI process, so replies take seconds longer than an API.
