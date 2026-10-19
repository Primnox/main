# Spec: Desktop Sign-in with GitHub

**Created**: 2026-09-21
**Status**: draft
**Author**: Aniketh Pani
**Epic**: none

> Ports the Primnox Web GitHub plan ([ARCHITECTURE_WEB.md](../../docs/ARCHITECTURE_WEB.md) §3.5, §8, §9.2) to the desktop app. The web build puts the GitHub App's private key on a server (Render). Desktop has no server, and a secret shipped in the installer is a secret anyone can extract. This spec makes the whole GitHub side work from the public client ID alone.

---

## Problem

The desktop app has no idea who is using it. Every install is anonymous, and a user's chats exist only on the one disk they were written on. The "your data, encrypted, in your own GitHub repo" design was only ever built for Primnox Web, and its server-side half can't be copied: Render held the App private key and the client secret, and neither can go in a desktop installer.

## Goal

- **First launch:** you sign in with GitHub once, using the device flow and only the public client ID. After that the app opens with no network, indefinitely, until you sign out.
- **Backup:** when backup is turned on, an encrypted snapshot of `primnox.db` lands in a private `primnox-data` repo in your own account. When it's off, nothing leaves the machine.

Measured by:
- Zero secrets in the bundle: no client secret, no App private key. Checked by searching the built installer.
- A signed-in user who launches offline never sees the sign-in screen and makes no network call on startup.
- With the vault off, zero requests reach GitHub's contents or git endpoints (asserted in tests).
- A pushed snapshot decrypts with the 12 words, offline, into a SQLite file that passes `PRAGMA integrity_check`.

## Decisions (locked 2026-09-21)

| # | Decision | Consequence |
|---|---|---|
| D1 | **GitHub is the account.** No Supabase, no Render, no email/password on desktop. | Desktop accounts aren't Primnox Web accounts. Sharing data with the web build is a separate project. |
| D2 | **Sign-in is required once, then the app works offline.** | The first launch needs internet. After that, startup only reads a local file. |
| D3 | **Encryption stays optional.** Setting up the 12-word vault is offered, never forced. **Without the vault there's no backup. Nothing is ever pushed in plaintext.** | The repo is only created when backup is turned on. Skipping encryption means nothing leaves the machine. *Can be flipped, but that means a spec change with a warning screen, and it's recommended against.* |
| D4 | **Same GitHub App as web:** `primnox-data`, App ID `4795192`, client ID `Iv23linRbZTuOBh9z7HD`. Device flow gives a user access token. | Checked against GitHub's docs on 2026-09-21. The device flow needs no `client_secret`. Refreshing a token that came from the device flow also needs no `client_secret`. Access tokens last 8 hours, refresh tokens 6 months. |
| D5 | **The sign-in gate is onboarding, not a security boundary.** | A local app can't force its own user to log in. No obfuscation, no tamper detection, and nothing that pretends otherwise. |

## User Stories

- As a new user, I want to sign in with GitHub once, so that Primnox knows who I am without making me create yet another account.
- As a signed-in user on a plane, I want Primnox to open straight into my chats, with no sign-in screen and no spinner waiting on GitHub.
- As a user who turned on encryption, I want an encrypted copy of my data in a private repo in my own account, so that a dead laptop doesn't mean lost chats.
- As a user who skipped encryption, I want to be certain that nothing I wrote left my machine.
- As an existing user updating to this version, I want every chat still there after I sign in.

## Requirements

### Must-have

**Sign-in**

1. **Sign-in screen.** A full-window screen appears whenever no account is cached. The rail, settings and chats are all unreachable behind it. The title bar and window controls still work.
2. **Device flow runs in the backend:**
   - The backend sends `POST https://github.com/login/device/code` with the client ID.
   - The screen shows the returned `user_code`, a copy button, and an **Open GitHub** button. The backend opens `verification_uri` with `webbrowser.open`, because the Tauri shell has no opener plugin.
   - The backend polls `POST /login/oauth/access_token` at `interval`. It handles `authorization_pending`, `slow_down` (adds 5 seconds to the interval, as GitHub requires), `expired_token`, `access_denied` and `device_flow_disabled`.
3. **On success:**
   - Call `GET /user` and cache `github_id`, `login`, `name` and `avatar_url` in `account.json` (see Data Model).
   - Access token, refresh token and both expiry times go in the **OS keyring only** (service `primnox2-account`).
   - Tokens never go in `primnox.db`, logs, HTTP responses, or anything sent to the frontend.
4. **Token refresh.** Before any GitHub call, an expired access token is refreshed using `client_id`, `refresh_token` and `grant_type=refresh_token`. No `client_secret` is sent.
   - If refresh fails (token revoked, or the 6-month refresh window passed), the backend sets `reauth_needed`.
   - The app keeps working. Only backup pauses.
   - Settings › Account shows a non-blocking "Sign in again" prompt.
5. **Offline startup.** Whether to show the sign-in screen is decided from `account.json` alone. No network call happens on the startup path.

**Backup** (off unless turned on; every step also works from Settings › Account)

6. **Backup offer.** After the first successful sign-in, one screen appears: "Keep an encrypted backup in your GitHub?" with **Turn on backup** and **Not now**.
   - **Not now** opens the app.
   - **Turn on backup** starts the setup:
     - If the vault is off, it runs the 12-word setup first: show the words, then confirm 3 randomly chosen words.
     - If the vault is already on, that step is skipped.
7. **Installation check.** The backend calls `GET /user/installations` and looks for `app_id == 4795192`.
   - If the App isn't installed, the setup shows **Install Primnox on GitHub**, which opens `https://github.com/apps/primnox-data/installations/new`, plus an **I've installed it** button that checks again.
8. **Repo:**
   - `GET /repos/{login}/primnox-data`. On 404, create it with `POST /user/repos` using `{name: "primnox-data", private: true, auto_init: true, description}`.
   - If the repo exists **and is public**, refuse and never push. The error message names the repo.
   - If the repo exists and is private (for example, Primnox Web created it), reuse it.
9. **Attach the repo** to the installation with `PUT /user/installations/{id}/repositories/{repo_id}`. A 4xx response is ignored when the installation already covers all repos. (`PUT` is GitHub's verb here, not an endpoint of ours.)
10. **Consistent snapshot.** Use SQLite's online backup API (`sqlite3.Connection.backup`) to copy the database into a temporary file, encrypt that with the vault key in the existing `PRN2` format, then securely delete the temporary plaintext.
    - **Don't read the live file's bytes** the way `vault.sync_vault` does: `primnox.db` runs in WAL mode (`storage/db.py:108`), so a raw read can miss committed transactions that are still in `-wal`, or copy pages half-written.
11. **Push:**
    - Each device gets its own branch, `backup/{device_id}`, so pushes never touch Primnox Web's layout on `main` and two devices never race each other.
    - Files: `desktop/primnox.db.vault` plus `desktop/meta.json`. The meta file is cleartext and holds only format version, database schema version (what a restore has to check before opening the file; the backend has no app version), `created_at`, ciphertext size and ciphertext SHA-256. Nothing about the content.
    - Each push creates a blob, then a tree, then a commit **with no parent**, then force-updates the branch ref. The repo keeps only the latest snapshot per device instead of growing by the size of the database on every push.
    - Updating the ref is the atomic switch. An interrupted push leaves the previous snapshot intact.
12. **Schedule:**
    - Push once when backup is set up.
    - After that, push at most once per `backup_interval_hours` (a setting, default 24), and only when the snapshot's plaintext SHA-256 differs from the last one pushed.
    - Settings has a **Back up now** button.
    - Never push at shutdown: shutdown has to stay fast, and a push can take minutes.
13. **Size limit.** If the ciphertext is over 95 MB (GitHub's per-file limit is 100 MB), skip the push and show the size in the error. Splitting large files isn't built.
14. **Vault-off guarantee.** The backup path checks that the vault is enabled and that its key is in the keyring before building anything.
    - Turning the vault off while backup is on turns backup off.
    - Nothing further is pushed. The existing branch stays where it is.

**Account settings**

15. **New Settings › Account tab**, first in `SETTINGS_TABS`. It shows:
    - Avatar and `@login`.
    - Backup status: off, needs install, ready (with last backup time), running, or error (with message), plus a link to the repo.
    - Buttons: **Back up now**, **Turn on backup** / **Turn off backup**, **Sign out**.
16. **Sign out:**
    - Clears the keyring tokens and the account section of `account.json`, then returns to the sign-in screen.
    - Local chats, the vault and the repo are left alone.
    - The app can't revoke a GitHub App user token itself (that needs the client secret), so the screen says so and links to `https://github.com/settings/apps/authorizations`.
17. **Turn off backup** stops pushes. It doesn't delete the repo or the branch, and the screen says so.
18. **Account switch.** `account.json` keeps `last_owner_id` even after sign-out. If a *different* GitHub account signs in on this machine, backup stays off until the user confirms. That way user A's data, even encrypted, never lands in user B's repo without anyone deciding it should.

### Nice-to-have

- The avatar in the rail's account row, which is where the board puts account actions.
- A list of this account's devices (the `backup/*` branches) in Settings › Account.

### Out of scope

- **Restoring from backup on a new machine.** That's the next spec. It needs a download, the 12 words, and a backend restart before the database opens, because `unlock_vault` only runs before `db.configure()`. Until then, backups are checked by a round-trip decryption test, not by a restore screen.
- **Syncing** between two desktops, or between desktop and Primnox Web. Restore isn't sync.
- Email/password, other identity providers, and Supabase on desktop.
- **Plaintext backup** (D3).
- Splitting snapshots over 100 MB.
- Licensing or entitlement enforcement (D5).
- Revoking tokens server-side, which needs the client secret.
- **Reusing the sign-in token for the GitHub integration** on `feature/integrations`. The `primnox-data` App only sees one repo; the integration needs broad read access. They stay separate credentials.

## Data Model

No change to the `primnox.db` schema. The account has to be readable **before** the database opens: the sign-in screen renders first, and the vault may still be locked at that point. So it's a file, `APPDATA / "account.json"`, next to `primnox.db`, written atomically (write a temp file, then `os.replace`). It contains no secrets.

```json
{
  "version": 1,
  "device_id": "3f1c…",
  "last_owner_id": 1234567,
  "account": {
    "github_id": 1234567,
    "login": "cyanexani",
    "name": "Kakanur Aniketh Pani",
    "avatar_url": "https://avatars.githubusercontent.com/u/1234567",
    "signed_in_at": "2026-09-21T13:00:00Z",
    "reauth_needed": false
  },
  "backup": {
    "enabled": false,
    "installation_id": null,
    "repo_full_name": null,
    "repo_id": null,
    "branch": "backup/3f1c…",
    "last_pushed_at": null,
    "last_snapshot_sha256": null,
    "last_error": null
  }
}
```

- `device_id` and `last_owner_id` survive sign-out. `account` becomes `null` on sign-out.
- Keyring service `primnox2-account` holds `access_token`, `refresh_token`, `access_expires_at` and `refresh_expires_at`.
- The vault key is read through a new public accessor in `storage/vault.py`, not by importing the private `_keychain_load`.

Repo layout. The `backup/*` branches are new; `main` stays owned by Primnox Web (§9.2):

```
primnox-data  (private)
├── main                       ← Primnox Web's layout, never touched by desktop
└── backup/{device_id}         ← one orphan commit, force-updated each push
    └── desktop/
        ├── primnox.db.vault   PRN2 · AES-256-GCM(gzip(sqlite backup)), 12-word key
        └── meta.json          {format, schema_version, created_at, bytes, sha256}  (cleartext)
```

## API Changes

These are loopback FastAPI routes behind the existing origin/CSRF middleware. They're RPC-style (only `GET` and `POST`, no path parameters) and use snake_case JSON. While `state == signing_in` or `backup.state == running`, the UI polls `GET /account` every 2 seconds and stops on any other state. It doesn't listen on `/ws`: the sign-in screen renders before the shell mounts, and the socket belongs to `useChat` inside the shell (see the plan's "Deviation" note).

Errors are `{"detail": {"code": "<code>", "message": "<sentence a person can act on>"}}`. The UI switches on `code` and shows `message`.

**`GET /account`**
```json
{
  "state": "signed_in",
  "user": { "login": "cyanexani", "name": "Kakanur Aniketh Pani", "avatar_url": "https://…" },
  "reauth_needed": false,
  "device": null,
  "backup": {
    "state": "ready",
    "repo_full_name": "cyanexani/primnox-data",
    "repo_url": "https://github.com/cyanexani/primnox-data/tree/backup/3f1c…",
    "install_url": null,
    "last_pushed_at": "2026-09-21T13:04:10Z",
    "last_error": null
  }
}
```
- `state` is one of `signed_out`, `signing_in` or `signed_in`.
- While a flow runs, `device` is `{ "user_code": "WDJB-MJHT", "verification_uri": "https://github.com/login/device", "expires_at": "…", "status": "pending", "error": null }`. It is also present while already signed in, when Settings is re-authenticating, and it stays after a flow ends badly (`expired`, `denied`, `disabled`, `failed`) so the screen can say which.
- Also returned: `credentials_saved` (false when there's no OS keyring, edge case 8) and `revoke_url`.
- `backup.state` is one of `off`, `needs_install`, `ready`, `running`, `error` or `blocked_account_mismatch`.

| Route | Does | Errors |
|---|---|---|
| `POST /account/signin/start` | Starts the device flow and background polling. Calling it again while a flow is running returns the same code. | 502 `github_unreachable`, 503 `device_flow_disabled` |
| `POST /account/signin/open` | Opens `verification_uri` in the default browser. | 409 when no flow is active |
| `POST /account/signin/cancel` | Stops polling and clears the pending code. | — |
| `POST /account/signout` | Clears tokens and `account`. Keeps data. | — |
| `POST /account/backup/enable` | Installation check, then repo, then attach, then first push. Returns the `backup` block. | 409 `vault_off`, 409 `repo_public`, 409 `account_mismatch`, 401 `reauth_needed` |
| `POST /account/backup/confirm_owner` | Accepts a new GitHub account on a machine that belonged to a different one (req. 18). | — |
| `POST /account/open` | Body `{ "target": "install" \| "revoke" \| "repo" }`. Opens that GitHub page in the user's own browser, where they are already signed in to GitHub. It takes a page name and never a URL. *Added during the build: a webview popup would not be signed in to GitHub.* | 400 `unknown_page`, 409 `no_repo` |

Every route returns the whole `GET /account` view, so the UI replaces its state with what came back.
| `POST /account/backup/disable` | Stops pushes. Deletes nothing. | — |
| `POST /account/backup/run` | Pushes now. | 409 `backup_off`, 413 `snapshot_too_large`, 401 `reauth_needed` |

## UI Changes

Built with Fluent UI v9 components and the project tokens from the Fluent migration. No hand-rolled CSS. Every screen designs its loading, error, empty and success states.

**Files**

| File | Change |
|---|---|
| `frontend/src/app/App.tsx` | **Sign-in gate.** Fetches `GET /account` before rendering the shell. For `signed_out` or `signing_in` it renders `<SignInScreen/>` inside the frame, keeping `FluentTitleBar` so window controls work. For `signed_in` it renders the shell as it does today. |
| `frontend/src/app/account/SignInScreen.tsx` *(new)* | **Sign-in screen.** Details below. |
| `frontend/src/app/account/BackupSetup.tsx` *(new)* | **Backup offer and setup.** Details below. Used both at first run and from Settings. |
| `frontend/src/app/settings/AccountTab.tsx` *(new)* | **Account tab.** Requirements 15–18. |
| `frontend/src/app/views/SettingsView.tsx` | Adds `'Account'` as the first entry in `SETTINGS_TABS` and renders `AccountTab`. |
| `frontend/src/lib/crs.ts` | Types `Account`, `AccountBackup`, `DeviceCode`. Methods `account()`, `signinStart()`, `signinOpen()`, `signinCancel()`, `signout()`, `backupEnable()`, `backupDisable()`, `backupRun()`, `backupConfirmOwner()`. |

**Sign-in screen behaviour**
- **Default:** the Primnox mark and a primary **Sign in with GitHub** button.
- **Waiting for approval:** the `user_code` in large monospace text with a **Copy** button, a primary **Open GitHub** button, "Waiting for you to approve on GitHub…", and **Cancel**.
- **Code expired:** "That code expired" with **Get a new code**.
- **Access denied:** "You cancelled on GitHub" with **Try again**.
- **Offline:** "Primnox needs the internet once, to sign you in" with **Retry**.
- **`device_flow_disabled`:** "Sign-in isn't switched on for this build of Primnox". This is a configuration bug, not something the user did wrong, so the message says that.

**Backup setup behaviour**
- **Offer:** a short explanation (private repo in your account, only encrypted data is stored, the 12 words are needed to restore it) with **Turn on backup** and **Not now**.
- **12-word step:** skipped if the vault is already on. Reuses the vault setup behind `PrivacyTab`, then asks the user to confirm 3 of the words.
- **Install step:** only when needed. **Install Primnox on GitHub** opens the install page; **I've installed it** checks again.
- **Progress:** "Backing up…", then "Backed up · 2.4 MB".
- **Errors:** repo is public, snapshot too large, lost connection. Each one has a recovery action.

## Edge Cases

1. **First launch with no internet:** the offline state and Retry. There's no way past it (D2).
2. **Existing user updates to this version:** sees the sign-in screen once. Local data is untouched. If their vault is already on, backup setup skips the 12-word step.
3. **Device code expires** (after about 15 minutes) before approval: the expired state and a new code.
4. **User clicks Cancel on GitHub:** the backend gets `access_denied`, and the screen offers to try again.
5. **GitHub sends `slow_down`:** the polling interval goes up by 5 seconds. If it doesn't, GitHub rate-limits the client.
6. **Device Flow not enabled on the App:** GitHub returns `device_flow_disabled`, so the screen shows the configuration-error message and the log names the App setting.
7. **App still private** and the user isn't its owner: a private App can only be installed by the account that owns it. It's unverified whether non-owners can even finish signing in. Make the App public before testing with a second account (see Dependencies).
8. **Keyring unavailable** (Linux without Secret Service, or this dev machine after the backend is restarted from Claude tools):
   - Sign-in still works for that session, and `account.json` is still written, so the sign-in screen stays passed.
   - Backup shows "Can't store GitHub credentials on this system".
9. **Token revoked, or refresh window expired:** `reauth_needed` is set. The app keeps working and backup pauses with a banner. It never locks the user out (D2).
10. **`primnox-data` exists and is public:** refuse, name the repo, and tell the user to make it private.
11. **`primnox-data` was created by Primnox Web:** reuse it. Desktop writes only to `backup/*` and never touches `main`.
12. **Snapshot over 95 MB:** skip with the size in the message (req. 13).
13. **Push interrupted** (laptop sleeps, network drops): the unreferenced blob, tree and commit are harmless. The ref update is the only visible change, so the previous snapshot survives.
14. **Vault turned off while backup is on:** backup turns off, and the branch stays as it was.
15. **A different GitHub account signs in** on a machine with an earlier owner's data: backup reports `blocked_account_mismatch` until confirmed (req. 18).
16. **Double-click on Sign in,** or two windows open: `signin/start` returns the same code while a flow is running.
17. **Clock skew makes an access token look valid when it isn't:** on a 401, refresh once and retry once. Only a refresh failure sets `reauth_needed`.
18. **Database written while a snapshot is being taken:** the SQLite backup API gives a consistent point-in-time copy, which a raw read wouldn't.

## Testing Criteria

**Backend** (pytest in the L0–L2 suite; GitHub is mocked at the HTTP layer and the suite makes no real network calls)

Happy path:
- The device flow goes from pending to success. The account is cached, and the tokens are in the keyring only: searching `account.json` and `primnox.db` for the token strings finds nothing, and no `/account` response contains them.
- **Offline startup:** with `account.json` present and every outbound call rigged to raise, `GET /account` returns `signed_in` and no outbound call was attempted.
- **Refresh:** the request body contains `client_id`, `refresh_token` and `grant_type`, and **has no `client_secret` key.**
- **Backup enable:**
  - With the App installed and the repo missing, it creates a private repo, attaches it, and pushes one orphan commit on `backup/{device_id}`.
  - A second push still leaves exactly one commit on that branch.
  - The pushed blob decrypts with the 12-word key into SQLite that passes `integrity_check`.
- **Sign out** clears the keyring and `account`, and leaves `primnox.db`, `.vault`, `device_id` and `last_owner_id`.

Edge cases:
- `slow_down` raises the interval. `expired_token`, `access_denied` and `device_flow_disabled` each map to their own state and error code.
- **Vault off:** `backup/enable` returns 409 `vault_off`, and `backup/run` makes **no** request to any contents or git-data endpoint.
- **WAL consistency:** insert rows without checkpointing so they're only in `-wal`, snapshot, decrypt, open, and the rows are there. *(This test fails against a `read_bytes()` snapshot, which is the point.)*
- A public repo is refused. A snapshot over 95 MB returns 413 and nothing is uploaded.
- An account mismatch blocks backup until `confirm_owner`.
- A 401 triggers one refresh and one retry. If the refresh fails, `reauth_needed` is set and the app state is otherwise unchanged.

**Frontend** (Vitest + Testing Library)
- `signed_out` renders the sign-in screen, and no shell element (rail, composer, settings) is in the DOM. `signed_in` renders the shell.
- The code and Copy button appear, and the expired, denied, offline and misconfigured states render their own copy and actions.
- In backup setup, **Not now** leads to the shell. **Turn on backup** with the vault off shows the 12-word step first.

**In real use** (the V2 acceptance bar: tested for real, not just unit tests passing)
- A real device-flow sign-in against the real App with the owner account, then with a **second, non-owner GitHub account**. This proves the App is public and the install path works.
- Sign in, disconnect the network, relaunch: the app opens straight into chats.
- Download `desktop/primnox.db.vault` from GitHub, decrypt it offline with the 12 words using a script, and the chats are in it.

## Dependencies

- **The user, in the `primnox-data` App settings on GitHub:**
  - **Enable Device Flow.**
  - **Make the App public.**
  - Keep Administration: write, Contents: write and Metadata: read (already set for Primnox Web).
- `httpx`, already used by `feature/integrations`. Add it to `backend/requirements.txt` explicitly rather than relying on it arriving through another package.
- `keyring` and `cryptography`, both already present.
- A public key accessor in `storage/vault.py`.
- Merge order: `feature/integrations` also edits `app.py` to add a router, so whichever merges second resolves one small conflict.

## Open Questions

1. **Can `POST /user/repos` succeed with a GitHub App user token before the App is installed on the account?** Verify this with the real App on day 1 of the build, right after Device Flow is enabled. If it can't, the order is install, then create, then attach. The install page needs at least one repo selected, or "All repositories". Web's `bootstrapUserRepo` already runs install, then create, then attach, so that order is known to work.
2. **D3 can be reversed.** If unencrypted backup is ever wanted, it's a spec change with its own warning screen. Recommended against.

---

## Revision 2 (2026-09-22): Primnox Web's login, ported

**Reverses D1.** The user chose to port Primnox Web's login: desktop now signs in to the **same Supabase account as Primnox Web**. This restores the web's own rule D5 (ARCHITECTURE_WEB.md §8): **identity and repo access are two separate relationships.**

| | Revision 1 | Revision 2 |
|---|---|---|
| Who you are | GitHub user, through the `primnox-data` device flow | **Supabase user** (same account as web), via email and password, or "Continue with GitHub" |
| Which repo backup writes to | the same GitHub token | **"Connect GitHub"**: the `primnox-data` device flow, as a step inside backup setup and in Settings |
| Gate decided by | `account.json` | unchanged: `account.json`, no network call |

### What's added
- **Email and password.** Sign in, and create an account ("New here? Create an account"), the same as web's AuthGate.
  - The backend calls Supabase's auth API (`/auth/v1/token?grant_type=password`, `/auth/v1/signup`) with the public anon key. That key already ships in the web bundle.
  - The live project allows sign-up and confirms email addresses automatically (checked on 2026-09-22 via `/auth/v1/settings`). If confirmation is ever switched on, sign-up says "Check your email" instead of signing in.
- **Continue with GitHub.** Supabase's own GitHub sign-in, using PKCE (S256) in your normal browser.
  - It returns to `GET http://127.0.0.1:4109/account/oauth/callback?flow=<random>`.
  - The backend exchanges the code with the verifier only it holds. A `flow` value that doesn't match the pending sign-in, or one that has already been used, is refused.
- **Tokens.** The Supabase refresh token goes in the OS keyring, in its own slot next to the GitHub token. `account.json` stores `user_id`, `email`, `name`, `avatar_url` and `provider`. The password is never stored, logged or echoed back.
- **Sign out.** Revokes the Supabase session (best effort), then clears both credentials and the account. Chats, the vault and the repo stay.
- **The owner check** (`last_owner_id`) now compares Supabase user ids.

### Needs the user (Supabase dashboard)
- **P3:** Authentication › URL Configuration › Redirect URLs: add `http://127.0.0.1:4109/**`. Until it's there, Supabase sends the browser back to the web app instead, and desktop "Continue with GitHub" can't finish. Email and password work without it.

### Out of scope, still
- Sharing data between desktop and web. One account, but separate data.
- Password reset. Web doesn't have it either. It's a follow-up for both.
- Magic links and other providers.
