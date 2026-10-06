# Plan: Desktop Sign-in with GitHub

**Spec**: .planning/specs/desktop-github-signin.md
**Epic**: none
**Created**: 2026-09-21
**Status**: draft

**Stack:** Python/FastAPI backend (`backend/primnox2`) + React/Fluent UI v9 in Tauri (`frontend/`). This is a full-stack plan: backend first, then frontend. The two sides meet at the HTTP contract, which is already fixed in the spec, so frontend Phases 5–6 can start before the backend is finished.

**Branch:** `feature/desktop-github-signin` in `.worktrees/desktop-github-signin`, forked from `feature/primnox-new-ui` at HEAD. Use a worktree because the main checkout has another session's uncommitted edits to `app.py`. Merging will touch `app.py` in two places: `include_router` and the startup hook.

---

## Prerequisites (you, before any real-world test)

| # | What | State |
|---|---|---|
| P1 | `primnox-data` App › **Enable Device Flow** | **OFF.** I probed it on 2026-09-21: `POST /login/device/code` returned `device_flow_disabled`. The client ID `Iv23linRbZTuOBh9z7HD` is valid. |
| P2 | `primnox-data` App › **Make public** | Still open from the Primnox Web work. |

Phases 1–6 don't depend on either one: GitHub is mocked at the HTTP layer throughout. Only Phase 7's real-world checks need them.

---

## Architecture

The code follows the `feature/integrations` pattern: a self-contained package with its own `APIRouter`, kept out of `app.py`. Handlers that call GitHub are plain `def`, so FastAPI runs them on its thread pool, and a slow GitHub can't stall the websocket that's streaming a reply. Background work runs on a daemon thread, like the sandbox warm-up and OmniRoute threads in `app.py`.

The layers follow `ARCHITECTURE.md`:
- `routes` calls the managers (`signin`, `backup`).
- The managers call the service (`github`) and the stores (`state`, `tokens`, `snapshot`).
- `github.py` makes HTTP calls and nothing else. It never touches disk or the keyring.

### Components

| Component | Type | Purpose |
|---|---|---|
| `account/state.py` | Store | `account.json`: atomic read/write, `device_id`, `last_owner_id` (req. 3, 18; Data Model) |
| `account/tokens.py` | Store | Tokens in keyring service `primnox2-account`. Falls back to memory for the session when no keyring exists (req. 3, edge case 8) |
| `account/github.py` | Service | httpx client: device flow, refresh, user, installations, repos, git data. Refreshes and retries once on 401. Transport is injectable for tests (req. 2, 4, 7–9, 11, edge case 17) |
| `account/signin.py` | Manager | Device-flow state machine on a daemon thread. Start is idempotent, plus cancel and sign-out (req. 1–5, 16, 18; edge cases 3–6, 16) |
| `account/snapshot.py` | Store | SQLite online backup to a temp file, sealed with the vault key, temp securely deleted (req. 10; edge case 18) |
| `account/backup.py` | Manager | Enable (vault check, installation, repo, attach), push (orphan commit on `backup/{device_id}`), schedule, disable, confirm owner (req. 6–9, 11–14, 17, 18) |
| `account/routes.py` | Router | `GET /account` and the 8 `POST` routes from the spec |
| `SignInScreen` | Component | The sign-in screen: code, copy, open, waiting, expired, denied, offline, misconfigured |
| `BackupSetup` | Component | Offer, then 12 words, then install, then progress. Used at first run and from Settings |
| `RecoveryWords` | Component | Shows the 12 words and asks for 3 back. Extracted so `PrivacyTab` and `BackupSetup` share one copy |
| `AccountTab` | Component | Settings › Account (req. 15–18) |
| Sign-in gate in `App.tsx` | Component logic | `GET /account` decides between sign-in screen and shell. "Backend still booting" is not "signed out" |

### New files

| File | Location | Purpose |
|---|---|---|
| `__init__.py` | `backend/primnox2/account/` | package |
| `state.py`, `tokens.py`, `github.py`, `signin.py`, `snapshot.py`, `backup.py`, `routes.py` | `backend/primnox2/account/` | above |
| `test_account_state.py`, `test_account_tokens.py`, `test_account_github.py`, `test_account_signin.py`, `test_account_snapshot.py`, `test_account_backup.py`, `test_account_http.py` | `backend/tests/` | one per module |
| `decrypt_backup.py` | `backend/scripts/` | Offline check: download the `.vault`, enter the 12 words, get SQLite plus `integrity_check` (spec: real-world tests) |
| `SignInScreen.tsx`, `BackupSetup.tsx`, `RecoveryWords.tsx` | `frontend/src/app/account/` | above |
| `AccountTab.tsx` | `frontend/src/app/settings/` | above |
| `vitest.config.ts`, `tests/setup.ts` | `frontend/` | The frontend has no test runner today. Copy the config from `packages/ui` |
| `account-api.test.ts`, `SignInScreen.test.tsx`, `BackupSetup.test.tsx`, `AccountTab.test.tsx`, `AppGate.test.tsx` | `frontend/tests/` | UI tests |

### Files to change

| File | What changes | Why |
|---|---|---|
| `backend/primnox2/storage/vault.py` | Public `current_key()` and `seal(data, key)` wrapping `_keychain_load` and `_encrypt_bytes` | Spec Data Model: no importing private helpers |
| `backend/primnox2/settings/tunables.py` | `_t("backup.interval_hours", 24, int, 1, 720, …)` | Req. 12. A tunable rather than a magic number, and it shows up in the Tuning tab for free |
| `backend/requirements.txt` | `httpx` | Spec Dependencies. It's already used by `feature/integrations` but only arrives through another package today |
| `backend/primnox2/app.py` | `include_router(account.routes.router)`; `backup.start_scheduler()` in `_startup` after `db.init()` | Wiring |
| `frontend/src/lib/crs.ts` | Account types and 9 API methods. An error helper that surfaces `detail.code` | Spec UI Changes |
| `frontend/src/app/views/SettingsView.tsx` | Add `'Account'` as the first entry in `SETTINGS_TABS` and render `AccountTab` | Req. 15 |
| `frontend/src/app/settings/PrivacyTab.tsx` | Use `RecoveryWords` for the word display | One recovery-words component, not two |
| `frontend/src/app/App.tsx` | The sign-in gate | Req. 1, 5 |
| `frontend/package.json` (+ lockfile) | `vitest`, `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom`; `"test": "vitest run"` | Spec: UI tests |
| `.planning/specs/desktop-github-signin.md` | **Done 2026-09-21.** The API section now describes polling and the `{code, message}` error shape | See "Deviation" below |

### Design details the spec leaves open

- **Error shape.** `HTTPException(status, detail={"code": "vault_off", "message": "<sentence a person can act on>"})`. The UI switches on `code` and shows `message`. It never shows a raw status.
- **Scheduler.** Nothing polls on a timer. The thread sleeps until `last_pushed_at + interval_hours`, or until a `threading.Event` wakes it when backup is enabled, disabled or run by hand. So there's no check-every-N-minutes constant, and the thread costs nothing while it sleeps.
- **Vault turned off.** No hook in `/vault/disable`. Every backup run re-checks `vault.is_enabled()` and `current_key()`. If either fails, backup switches itself off and records why. There's zero coupling between the two features, and it still catches the vault being turned off by any path, not just the one route.
- **Push atomicity.** Blob, then tree, then parentless commit, then `PATCH refs/heads/backup/{id}` with `force: true`, or `POST /git/refs` if the ref doesn't exist yet. Only the ref write is visible, so an interrupted push leaves the old snapshot in place (edge case 13).
- **Backend still booting.** Tauri starts the sidecar and the UI can load first. The gate treats a network error on `GET /account` as "booting": it shows a neutral splash and retries with backoff. Only a real `signed_out` response shows the sign-in screen. Without this, every cold start would flash the sign-in screen at signed-in users.

### Deviation from spec (deliberate)

The spec pushes account changes over `/ws`. But the sign-in screen renders **before** the shell mounts, and the socket belongs to `useChat` inside the shell, so there's no socket to listen on at that point. Instead, the UI polls `GET /account` every 2 seconds **only** while `state == signing_in` or `backup.state == running`, and stops on any other state. A sign-in lasts at most 15 minutes and a push lasts minutes, so the polling cost is trivial. The spec will be updated to match.

**Also changed during the build** (the spec already reflects all three):
- **`meta.json` records `schema_version`, not `app_version`.** The backend has no app version: `CRS_VERSION` lives in `app.py`, which imports `account.backup`, so reading it here would be a circular import. The database schema version is also what a future restore actually has to check, because `storage/db.py` refuses a database newer than the build that opens it.
- **New route: `POST /account/open`.** It takes a page name (`install`, `revoke` or `repo`), never a URL, and opens that page in the user's own browser. A webview popup wouldn't be signed in to GitHub, and the GitHub install page needs a signed-in session.
- **`device` is returned while already signed in,** so Settings can re-authenticate in place. The alternative, sign out and sign back in, would switch backup off.

---

## Tasks

Each task is one commit, touches at most 3 files, and includes its tests. Test IDs trace to the spec: R = requirement, E = edge case.

### Phase 1: Backend foundation (no network)

| # | Task | Files | Tests |
|---|---|---|---|
| 1 | **Account file.** Load and save atomically (temp file, then `os.replace`). Create `device_id` on first load. `account` becomes null on sign-out, but `device_id` and `last_owner_id` are kept. `version: 1`; an unknown version is refused rather than overwritten | `account/__init__.py`, `account/state.py`, `tests/test_account_state.py` | round-trip; atomic write leaves no partial file when the write fails; sign-out keeps `device_id` and `last_owner_id` (R16, R18) |
| 2 | **Token store.** `save`, `load`, `clear` in keyring service `primnox2-account`. With no keyring backend, keep tokens in memory and report `persisted=False` | `account/tokens.py`, `tests/test_account_tokens.py` | a fake keyring round-trips; no keyring means memory only and `persisted=False` (E8); `clear` removes everything |
| 3 | **Supporting changes.** `vault.current_key()` and `vault.seal()`; the `backup.interval_hours` tunable; `httpx` in requirements | `storage/vault.py`, `settings/tunables.py`, `requirements.txt` | `seal` output decrypts with `_decrypt_bytes` and the same key; the tunable clamps to 1–720 |

### Phase 2: GitHub client and sign-in (depends on Phase 1)

| # | Task | Files | Tests |
|---|---|---|---|
| 4 | **GitHub client.** Device code, poll, refresh, `/user`, installations, get/create repo, attach, blob/tree/commit/ref. Tokens come from `tokens.py`. It refreshes when a token is expired or a 401 comes back, then retries once. If refresh fails it raises `ReauthNeeded` | `account/github.py`, `tests/test_account_github.py` | the refresh body has `client_id`, `refresh_token` and `grant_type`, and **no `client_secret` key** (R4, D4); 401, one refresh, one retry (E17); refresh fails, `ReauthNeeded`; GitHub error JSON maps to typed errors |
| 5 | **Sign-in state machine.** Start (idempotent), poll thread, cancel, sign-out. Handles `authorization_pending`, `slow_down` (+5 s), `expired_token`, `access_denied`, `device_flow_disabled`. On success: `GET /user`, save tokens, write the account, flag a mismatch when `github_id` differs from `last_owner_id` | `account/signin.py`, `tests/test_account_signin.py` | pending then success (R2, R3); `slow_down` adds 5 s (E5); expired, denied and disabled each end in a distinct terminal state (E3, E4, E6); a second start returns the same code (E16); a different account sets the mismatch (E15); uses an injected clock with no real sleeps |

### Phase 3: Backup (depends on tasks 1–4)

| # | Task | Files | Tests |
|---|---|---|---|
| 6 | **Snapshot.** `sqlite3.backup()` into a temp file in `APPDATA`, sealed with `current_key()`, then the temp plaintext is securely deleted. Returns the ciphertext and the plaintext SHA-256 | `account/snapshot.py`, `tests/test_account_snapshot.py` | **rows that exist only in `-wal` are present after decrypting** (R10, E18; this fails against `read_bytes()`); the decrypted copy passes `integrity_check`; no temp plaintext is left behind, even when sealing raises |
| 7 | **Backup setup.** Refuse when the vault is off, then refuse on an account mismatch, then check the installation (`needs_install` plus `install_url`), then get or create the repo (refuse a public one), then attach it (ignore a 4xx on all-repos installs). Plus `disable` and `confirm_owner` | `account/backup.py`, `tests/test_account_backup.py` | vault off: `vault_off` and **zero** git/contents requests recorded by the mock transport (R14, D3); App not installed: `needs_install` (R7); repo missing: created private with `auto_init` (R8); public repo: `repo_public` and no push (E10); existing private repo reused (E11); mismatch blocked until `confirm_owner` (R18) |
| 8 | **Push and schedule.** Size guard at 95 MB, then blob, tree (`desktop/primnox.db.vault`, `desktop/meta.json`), orphan commit, and create or force-update `backup/{device_id}`. Skip when the plaintext SHA is unchanged. The scheduler thread sleeps until due or until woken. Every run re-checks the vault | `account/backup.py`, `tests/test_account_backup.py` | first push creates the ref; a second push still leaves **exactly one** commit (R11); over 95 MB means 413 and no blob uploaded (R13, E12); ref write fails, previous ref untouched (E13); same SHA means no push (R12); vault off mid-life, backup switches itself off (E14); `meta.json` contains only its 5 fields (R11) |

### Phase 4: HTTP (depends on Phases 2 and 3)

| # | Task | Files | Tests |
|---|---|---|---|
| 9 | **Router and wiring.** Router with `GET /account` and the 8 `POST`s; errors as `{code, message}`; `include_router`; start the scheduler in `_startup` | `account/routes.py`, `app.py`, `tests/test_account_http.py` | **no response body ever contains a token string** (R3); offline `GET /account` with a signed-in file answers `signed_in` and makes **no** outbound call (R5); a foreign `Origin` on a `POST` gets 403 (the existing CSRF middleware covers the new routes); `signout` keeps `primnox.db` and `.vault` (R16) |

### Phase 5: Frontend client (the contract is in the spec, so this can run alongside Phases 1–4)

| # | Task | Files | Tests |
|---|---|---|---|
| 10 | **Test runner.** Add Vitest to `frontend` (config copied from `packages/ui`: jsdom, setup file) | `frontend/package.json`, `frontend/vitest.config.ts`, `frontend/tests/setup.ts` | a smoke test runs; `npm run build` still passes |
| 11 | **API client.** Account types and 9 methods in `crs.ts`; the error helper surfaces `detail.code` and `detail.message` | `frontend/src/lib/crs.ts`, `frontend/tests/account-api.test.ts` | methods call the right routes with `POST`; the `{code, message}` error is surfaced intact |

### Phase 6: Frontend UI (depends on tasks 10 and 11)

| # | Task | Files | Tests |
|---|---|---|---|
| 12 | **Sign-in screen.** Polls every 2 s only while `signing_in` | `app/account/SignInScreen.tsx`, `tests/SignInScreen.test.tsx` | code shown and copyable; Open GitHub calls `signinOpen`; expired, denied, offline and `device_flow_disabled` each render their own copy and action (E1, E3, E4, E6); polling stops on a terminal state |
| 13 | **Recovery words.** `RecoveryWords` (show 12, confirm 3 at random) and `PrivacyTab` switched to use it | `app/account/RecoveryWords.tsx`, `app/settings/PrivacyTab.tsx`, `tests/BackupSetup.test.tsx` | wrong words are refused; right words continue; `PrivacyTab` still shows the words after setup |
| 14 | **Backup setup screen.** Offer, then 12 words (only if the vault is off), then install step, then progress, then done or error | `app/account/BackupSetup.tsx`, `tests/BackupSetup.test.tsx` | **Not now** leads to the shell with no backup call; vault off shows the words step first (R6); `needs_install` shows Install and I've-installed-it (R7); `repo_public` and `snapshot_too_large` show their recovery copy (E10, E12) |
| 15 | **Account tab.** Avatar, login, backup status, Back up now, on/off, Sign out with the revoke link, mismatch confirm, reauth banner | `app/settings/AccountTab.tsx`, `app/views/SettingsView.tsx`, `tests/AccountTab.test.tsx` | Account is the first tab (R15); the reauth banner doesn't block (E9); mismatch shows confirm (R18); sign out calls `signout` and shows the revoke link (R16) |
| 16 | **Sign-in gate.** Splash while the backend boots, then the sign-in screen, then the backup offer (first sign-in only), then the shell | `app/App.tsx`, `tests/AppGate.test.tsx` | `signed_out`: no rail, composer or settings in the DOM (R1); `signed_in`: shell; network error: splash, not the sign-in screen (the booting case); the backup offer appears only right after a fresh sign-in (R6, E2) |

### Phase 7: Verification (depends on everything)

| # | Task | Files | Tests |
|---|---|---|---|
| 17 | **Offline decrypt script.** `decrypt_backup.py` (path and 12 words in, SQLite plus `integrity_check` out); `graphify update .` | `backend/scripts/decrypt_backup.py` | the script decrypts task 8's test output |
| 18 | **Full suites.** Backend suite: `test_facts_graph`, `test_knowledge_graph` ×6, `test_knowledge_http` ×3 and `test_memory` graph-reaches-prompt were already failing on the base commit, and a run taking about 450 s means the provider proxy is flaky, not that something regressed. Frontend `npm test` and `npm run build`; `packages/ui` tests | — | everything green except the listed pre-existing failures |
| 19 | **Real-world checks** (needs P1 and P2). Settle Open Question 1 first: can a GitHub App user token create the repo before the App is installed? Then: a real sign-in in the Tauri app; backup turned on; network disconnected and the app relaunched straight into chats; the `.vault` downloaded and decrypted with the script. **A second, non-owner GitHub account** (yours to provide) proves the App is public and the install path works | — | spec: real-world tests |

If Open Question 1 comes back "no", task 7 changes shape only: the installation check has to pass before creating the repo. That's already the order task 7 uses, so the only change is dropping the create-first attempt.

---

## Parallel vs Sequential

| Parallel group | Tasks | Why |
|---|---|---|
| A | 1, 2, 3 | independent modules |
| B | 4, 6 | `github.py` and `snapshot.py` only need Phase 1 |
| C (runs alongside backend) | 10 → 11 → 12, 13 | frontend works against the contract fixed in the spec |

| Sequential | Depends on | Why |
|---|---|---|
| 5 | 1, 2, 4 | the state machine writes account and tokens, and calls `github` |
| 7 | 1, 3, 4 | vault accessor, account file, GitHub calls |
| 8 | 6, 7 | pushes what the snapshot produces, into the repo that setup found |
| 9 | 5, 8 | the router exposes both managers |
| 14 | 11, 13 | uses the API client and `RecoveryWords` |
| 15 | 11, 14 | reuses `BackupSetup` from Settings |
| 16 | 12, 14 | the gate composes both screens |
| 17–18 | 9, 16 | verification needs the whole feature |
| 19 | 18, P1, P2 | real GitHub |

---

## Testing plan, mapped to the spec

| Layer | Covered by | Spec items |
|---|---|---|
| Data (account file, keyring, snapshot) | tasks 1, 2, 6 | R3, R10, R16, R18, E8, E18 |
| Service (GitHub client) | task 4 | R4, D4, E17 |
| Business logic (sign-in, backup) | tasks 5, 7, 8 | R2–R3, R6–R14, R18, E3–E6, E10–E16 |
| API (loopback HTTP) | task 9 | R3 (no tokens leak), R5 (offline), R16, CSRF |
| UI | tasks 12–16 | R1, R6, R7, R15–R18, E1–E4, E6, E9, E10, E12 |
| Real world | tasks 17, 19 | Goal metrics; Open Question 1; P1/P2 |

Every GitHub interaction in the suite goes through `httpx.MockTransport`, which records requests. That's what lets "vault off means zero git requests" (D3) be asserted rather than assumed. The suite makes no real network calls, and no test touches the real OS keyring: tests use a fake backend patched in.

---

## Gate 2

**Architecture**
- [x] Follows existing patterns: a router package like `integrations`, plain `def` for network handlers, daemon threads, keyring for secrets, tunables for settings, and a file next to `primnox.db` in `APPDATA`.
- [x] Each layer calls only the one below: routes call the managers (`signin`, `backup`), which call the service (`github`) and the stores (`state`, `tokens`, `snapshot`). The service never touches disk.
- [x] Components are in the right directories: `backend/primnox2/account/`, `frontend/src/app/account/`, `frontend/src/app/settings/`.

**Task breakdown**
- [x] All files to change are listed (10).
- [x] All new files are listed with locations.
- [x] Each task touches at most 3 files and is one commit.
- [x] Dependencies are explicit.
- [x] Parallel and sequential work is marked.

**Testing**
- [x] Data layer (tasks 1, 2, 6)
- [x] Business logic (tasks 4, 5, 7, 8)
- [x] API (task 9)
- [x] UI (tasks 12–16)
- [x] All 18 spec edge cases map to a test (table above; E7 is the P2 real-world check in task 19)

---

## Revision 2 plan (2026-09-22): port Primnox Web's login

| # | Task | Files |
|---|---|---|
| R1 | **Supabase auth service.** Password sign-in, sign-up, PKCE authorize URL, code exchange, refresh, logout. Every GoTrue error mapped to a code and a sentence a person can act on | `account/supabase.py`, `tests/test_account_supabase.py` |
| R2 | **Token slots.** `tokens.py` keeps a `supabase` slot next to `github` | `account/tokens.py`, `tests/test_account_tokens.py` |
| R3 | **account.json v2** (`account` becomes the Supabase user; the new `github` section is the repo connection), plus a v1 → v2 migration | `account/state.py`, `tests/test_account_state.py` |
| R4 | **Identity manager.** Password sign-in and sign-up, GitHub via PKCE loopback (the flow is bound to a random id and used once), sign-out that revokes the session, the owner check | `account/identity.py`, `tests/test_account_identity.py` |
| R5 | **The device flow becomes "Connect GitHub"** (`signin.py` renamed `github_connect.py`); it writes `data["github"]` | `account/github_connect.py`, `tests/test_account_github_connect.py` |
| R6 | **Backup needs a connected GitHub** (`github_not_connected`); the repo owner is the connected login | `account/backup.py`, `tests/test_account_backup.py` |
| R7 | **Routes.** Password sign-in and sign-up, GitHub start and cancel, the callback page (HTML-escaped), GitHub connect/disconnect | `account/routes.py`, `tests/test_account_http.py` |
| R8 | **Frontend.** The sign-in form (email, password, create-account toggle, Continue with GitHub, waiting-for-browser state); a Connect GitHub step in backup setup; Account tab sections for the Primnox account and the GitHub connection | `crs.ts`, `SignInScreen.tsx`, `BackupSetup.tsx`, `AccountTab.tsx`, `context.tsx`, `App.tsx` + tests |
| R9 | **Testing from every angle** (the `testing` skill): unit, contract, security (password never echoed, callback XSS, flow replay, CSRF), offline, concurrency, live Supabase config, and the real app in the preview. Then an independent review | — |
