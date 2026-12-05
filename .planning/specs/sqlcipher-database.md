# Spec: Encrypt primnox.db with SQLCipher

**Created**: 2026-12-05
**Status**: draft — implemented on `claude/festive-carson-my5f6q`, not yet tested on Windows
**Author**: Claude, for Aniketh Pani
**Epic**: none

> Measured first: `backend/scripts/bench_sqlcipher.py` (commit 0ceffa5). With a 64 MB page cache,
> warm memory search costs the same encrypted or not at 1k, 5k and 20k memories. Without it,
> SQLCipher search was 3–4× slower at 5k+.

---

## Problem

With the vault on, `primnox.db` is encrypted only while Primnox is **closed**. On startup,
`vault.unlock_vault()` writes the whole database back to disk in plaintext, and only a clean
shutdown (`lock_vault()`) encrypts it and deletes the plaintext. So:

- for the whole time the app is open, every chat, memory and setting sits unencrypted on disk;
- a crash, a forced quit, a power cut or a worker still busy after 10 s (`_shutdown()`) leaves the
  plaintext there until the next clean exit, which may never come;
- `lock_vault()` encrypts the main file's bytes only, so anything still in `primnox.db-wal` at that
  moment is not in the `.vault`.

## Goal

When encryption is on, `primnox.db` is a SQLCipher database: encrypted on disk at all times,
open or closed, with no change to what the rest of the backend sees.

Measured by:
- After the first restart with encryption on, the first 16 bytes of `primnox.db` are never
  `SQLite format 3\0`, while the app runs or after a hard kill.
- The same 12 words open the database and every GitHub backup, old and new.
- Memory search on the benchmark at 5k memories is within ±15 % of plaintext when warm.
- Existing `.vault` installs move over on their first start, with no data loss and no user action.

## Decisions

| # | Decision | Why |
|---|---|---|
| 1 | The SQLCipher key is the existing 32-byte vault key (PBKDF2-SHA512 of the 12 words), passed raw: `PRAGMA key = "x'<hex>'"`. | One secret for everything, as now. A raw key skips SQLCipher's own KDF, so opening a connection costs ~1 ms, not ~1 s. |
| 2 | The GitHub backup format does not change: a PRN2-sealed plaintext SQLite file. | Every existing backup and `scripts/decrypt_backup.py` keep working. |
| 3 | Conversion (plaintext → encrypted, encrypted → plaintext) happens **only at startup**, before `db.configure()`. | The live database has a cached connection per thread, and `db.configure()` cannot close other threads' (storage/db.py). Swapping the file under them is unsafe, and on Windows it fails. |
| 4 | Turning encryption on or off from Settings takes effect at the next start. Settings says so. | Follows from 3. Until then, "on" behaves exactly as today (a `.vault` snapshot, locked at clean shutdown). |
| 5 | `PRAGMA cache_size` = 64 MB on encrypted connections. | The benchmark: SQLCipher decrypts every page that falls out of the cache, which made warm search 3–4× slower with the default ~2 MB. |
| 6 | Package: `sqlcipher3-wheels` (community fork with Windows/macOS/Linux wheels). | `pysqlcipher3` does not install on Windows. The official `sqlcipher3-binary` is Linux-only. |
| 7 | SQLCipher 4 defaults, unchanged: AES-256-CBC per 4 KB page with an HMAC-SHA512 tag, so a tampered page fails to read instead of decrypting to garbage. `PRODUCT.md`'s "AES-256-GCM" now describes the backups only and was corrected. | Changing cipher settings would break compatibility with SQLCipher's own tools for no security gain. |

## States

Derived from the files on disk each time, never stored:

| State | primnox.db | Other files | `/vault` reports |
|---|---|---|---|
| `off` | plaintext or absent | — | `enabled: false` |
| `encrypted` | SQLCipher | — | `enabled: true` |
| `pending_encrypt` | plaintext or absent | `primnox.db.vault` (today's format, including old installs) | `enabled: true, pending: "encrypt"` |
| `pending_decrypt` | SQLCipher | `primnox.db.decrypt-pending` | `enabled: false, pending: "decrypt"` |

`locked` stays in the response for the old UI and is `true` only for `pending_encrypt` with no
plaintext present (today's meaning).

## Startup: `vault.prepare(db_path) -> key | None`

Runs in `app._startup()` in place of today's unlock block. Returns the key to open the database
with, or `None` for plaintext.

1. **Finish an interrupted conversion.** If `primnox.db.ready` exists, it was fully written and
   verified, so it wins: move `primnox.db` (if any) aside, rename `ready` into place, securely
   delete the old plaintext (or just delete the old ciphertext), then tidy up (step 5).
2. **Sweep half-written work:** `primnox.db.converting` and `primnox.db.legacy-plain`, the latter
   securely deleted.
3. **`pending_encrypt`:** the key must be in the keychain (else `PermissionError`, as today).
   - The source is the plaintext `primnox.db` if present. It is the newest copy, per today's
     crash reasoning in `_startup()`, and its WAL is checkpointed first.
   - Otherwise the source is the `.vault` decrypted to `primnox.db.legacy-plain`. SQLCipher's
     Python binding cannot open a database from memory.
   - `sqlcipher_export` into `primnox.db.converting`, copy `user_version`, then verify (below)
     and rename it to `primnox.db.ready`. Then finish as in step 1.
4. **`pending_decrypt`:** the same in reverse, exporting to a plaintext file. After it is in
   place, clear the keychain key and phrase and delete the marker.
5. **Tidy up** (idempotent): if `primnox.db` is SQLCipher, delete the `.vault`. If it is
   plaintext and the marker exists, clear the keychain and delete the marker.
6. **`encrypted`:** check the keychain key opens it. A wrong or missing key is a `PermissionError`.

**Verify** means: the new file opens (with its key, if any), `PRAGMA integrity_check` is `ok`,
and every table has the same row count as the source. Any failure deletes the new file, logs,
and leaves the source and state untouched. The app then boots as it would have before (still
`pending_*`), and tries again next start.

**Crash at any point:** before `ready` exists, the source is untouched and the work is redone.
After `ready` exists, step 1 completes it. No state needs a person to sort it out.

## What changes, file by file

| File | Change |
|---|---|
| `storage/db.py` | `configure(path, key=None)`. With a key, `connect()` opens through `sqlcipher3`, keys the connection first, then sets the 64 MB cache. Adds `IntegrityError`/`OperationalError` that cover both drivers, because `sqlcipher3`'s exceptions are not subclasses of `sqlite3`'s. |
| `kernel/events.py` | `except sqlite3.IntegrityError` → `except db.IntegrityError`. |
| `storage/vault.py` | `state()`, `is_encrypted_db()`, `prepare()`, conversions. `is_enabled()` follows the table above. `disable_vault()` writes the marker when the database is SQLCipher, and behaves as today otherwise. `setup_vault`, the PRN2 format and the KDF are unchanged. |
| `account/snapshot.py` | For a SQLCipher database, `sqlcipher_export` into the plaintext temp file inside one read transaction, then seal as now. The plaintext path is unchanged. |
| `app.py` | Startup calls `vault.prepare()` and passes the key to `db.configure()`. Shutdown locks only in `pending_encrypt`; an encrypted database needs nothing. `/vault` adds `pending`; `/vault/disable` returns it. |
| `requirements.txt`, `primnox_backend.spec` | `sqlcipher3-wheels`; hidden import `sqlcipher3.dbapi2` for the frozen build. |
| `frontend` `crs.ts`, `PrivacyTab.tsx` | Show "Takes effect the next time Primnox starts" when `pending` is set. The "Encrypted" card's copy says it is encrypted while open too. |

## Out of scope

- Unlocking from the UI with the 12 words when the keychain entry is lost. That gap is already
  listed under Known gaps in `PRODUCT.md`.
- Primnox Web (it never stores plaintext).
- Encrypting `assets/` and other files beside the database.

## Testing

New, all before the code (TDD):
- `db`: a keyed configure writes a non-SQLite header, round-trips data, and catches a CHECK
  violation as `db.IntegrityError`. The wrong key fails to open.
- `vault.prepare`:
  - plaintext with uncheckpointed WAL rows → encrypted, rows intact, `.vault` gone;
  - legacy locked `.vault` → encrypted, no `legacy-plain` left behind;
  - `ready` present with the database moved aside (a crash mid-swap) → finished on the next call;
  - a verify failure leaves the source byte-identical;
  - `pending_decrypt` → plaintext, keychain cleared, marker gone;
  - already encrypted → no-op;
  - missing key → `PermissionError`.
- `snapshot.take()` on an encrypted database → the sealed backup opens with the 12 words into a
  SQLite file that passes `integrity_check` (what `decrypt_backup.py` does).
- `/vault` reports `pending`.

Existing: the full backend suite must pass, with the same pre-existing exceptions as before.

## Risks

- **Windows is untested.** Wheels exist for CPython 3.11–3.14 on x64 and ARM64, but they come
  from a community fork. A Windows run of the benchmark and the vault tests is required before release.
- SQLCipher bundles its own SQLite (3.51.1 here, against Python's 3.53.1). Any feature newer than
  3.51 used by the schema would fail on encrypted databases. The full suite runs on plaintext, so
  the new tests run `db.init()` keyed to catch this.
- The first start after an update converts the whole database: seconds for a typical database,
  and it needs free disk equal to the database's size.

## Follow-ups done on the same branch

- **Restart now.** Settings shows a "Restart now" button while a change is pending (desktop app
  only). The Tauri command `restart_app` stops the backend and relaunches, so `prepare()` runs at once.
- **The 12 words stay in the keychain only while beta escrow is on.** `setup_vault` keeps only the
  derived key unless `keep_phrase`. Startup drops words left by older versions when escrow is off.
  Turning escrow on with encryption on asks for the words back (`409 words_needed`). Words that
  don't derive this vault's key are refused (`422 wrong_words`). Turning escrow off forgets them again.
  Why: the key opens only this computer's database. The words also open every GitHub backup.

## Open questions

- None. Windows testing (Risks) is still required before release.
