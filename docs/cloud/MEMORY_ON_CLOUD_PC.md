# Memory on the cloud computer (SQLCipher)

Decided 2026-12-09: each cloud computer keeps its own Primnox memory database
in **SQLCipher**, the same format the desktop app uses (PRODUCT.md: AES-256
pages with an HMAC-SHA512 tag per page). The key is never written to the cloud
computer's disk and never reaches a Primnox server.

Promise to users, in these words on the privacy page:

> Your memory on your cloud computer is encrypted at rest and unlocked only
> while you are using it. We never hold the key.

## §1 Where things live

| Thing | Where | Readable by |
|---|---|---|
| `memory.db` (SQLCipher) | The cloud computer's disk, owned by the `primnox-agent` Unix user, mode `600` | Nobody without the key |
| Database key (32 random bytes, one per cloud computer) | **RAM of the `primnox-agent` process only**, while unlocked | The agent process |
| Wrapped copy of the database key | Supabase, next to the user's vault blob, as `seal(DEK, dbKey, "primnox-cloud/db-key/v1:<workspace_id>")` | Nobody without the user's DEK |
| The user's DEK and passphrase | The user's browser or desktop, only while unlocked (`web/client/src/crypto/vault.ts`) | The user |
| Sync events between devices | Supabase / the user's GitHub repo, already AES-256-GCM sealed | Nobody without the DEK |

The cloud computer is treated as **one more device** of the user, like a second
laptop. It has its own database key, the same pattern as "two laptops have two
different vault phrases" in `backend/primnox2/account/escrow.py`.

## §2 Unlocking a session

```
 Browser / desktop                 Render relay            Cloud computer (agent)
 ─────────────────                 ────────────            ──────────────────────
 passphrase ─Argon2id→ KEK
 KEK ─unwrap→ DEK
 DEK ─unwrap→ dbKey
 dbKey ─seal(E2E session key)─────► forwards ciphertext ──► open → PRAGMA key = "x'<hex>'"
                                                            keeps dbKey in RAM only
```

1. The user opens their cloud computer from the web app or desktop app and
   types their passphrase **there**, never into the cloud computer.
2. The client unlocks the vault (Argon2id → KEK → DEK, existing code) and
   unwraps this cloud computer's database key.
3. It sends the key over the end-to-end channel (X25519 + AES-256-GCM, the
   same construction as SECURITY.md §5). The relay on Render only forwards
   ciphertext.
4. The agent keys the SQLCipher connection with the raw key
   (`PRAGMA key = "x'<64 hex chars>'"`, the same form as
   `backend/scripts/bench_sqlcipher.py`; a raw key skips SQLCipher's own
   PBKDF2 on every open) and keeps it in its own memory.

**First run** (no database yet): the client generates 32 random bytes, seals
them under the DEK, stores the wrapped copy in Supabase, and sends the key to the
agent, which creates `memory.db` and pulls the user's history through sync (§5).

**Pinning the agent's key.** The agent creates its X25519 key pair on first
boot and registers the public key with the API. So that the API can't swap
in a key of its own, the client shows the fingerprint as 6 words the first
time it connects, and pins it after that. If the key changes, the client warns
and refuses to send the database key until the user confirms again.

## §3 Locking

The database key is dropped, and the SQLCipher connection closed, when any of
these happens:

- the user presses **Lock** (web, desktop, or `primnox lock` in the terminal);
- 15 minutes with no client connected and no session using memory (configurable);
- the cloud computer stops, restarts or is deleted;
- the API revokes the workspace (`workspaces.revoked_at`).

After a lock, the disk holds only SQLCipher pages. Sessions keep running, but
memory calls answer `VAULT_LOCKED` until the user unlocks again.

Hardening inside the image (CODING_CLIS.md §6):

| Measure | Why |
|---|---|
| Agent runs as its own Unix user `primnox-agent`; the CLIs run as `primnox` with sudo off | A CLI, or code it runs, cannot read the agent's files or memory |
| `kernel.yama.ptrace_scope = 2` | Nothing can attach a debugger to the agent |
| No swap; `mlock` the key buffer; core dumps off (`ulimit -c 0`, `fs.suid_dumpable = 0`) | The key never lands on disk by accident |
| Zero the key buffer on lock | It doesn't linger in freed memory |
| `memory.db` and its `-wal` / `-shm` files in `/var/lib/primnox-agent`, mode `600` | Only the agent opens them |

## §4 How the coding CLIs use memory

The CLIs never get the database file or the key. They call the Primnox MCP
context server (PAID_PLAN.md §4):

- `primnox-mcp` is a small stdio command each CLI starts from its MCP config.
  It connects to the agent over a Unix socket (`/run/primnox-agent/mcp.sock`,
  group `primnox`, mode `660`).
- Tools: `memory.search`, `memory.add`, `session.summary`, `files.recent`.
  The agent runs the query against SQLCipher and returns only the results.
- Locked → `VAULT_LOCKED`. Tool turned off by the user → `TOOL_NOT_ALLOWED`.
- Memories marked private are never returned through MCP.
- Disclose once per tool: whatever a CLI reads from memory goes to that CLI's
  vendor under the user's own account.

## §5 Sync with the desktop and web

- Changes travel as the sealed events the web client already writes
  (`web/client/src/runtime`, `web/server/src/sync.ts`): envelopes in clear,
  payloads AES-256-GCM under the DEK. The cloud computer is just another
  device in that log.
- The agent needs the DEK to seal and open events, not only the database key.
  It receives both in §2 step 3, and both are dropped on lock. While the PC is
  locked, new events wait on the server and are applied at the next unlock.
- **Check in the spec phase:** the desktop derives its SQLCipher and backup
  keys from the 12 recovery words with PBKDF2-SHA512 (PRIMNOX_CONTEXT.md);
  the web vault uses Argon2id → DEK with a separate BIP-39 recovery wrap.
  Confirm both reach the same DEK for sync events before building this, or
  write down how the desktop joins.

## §6 What this does and doesn't protect against

| Threat | Protected? |
|---|---|
| Stolen disk, EBS snapshot or backup | **Yes.** Only SQLCipher pages |
| Cloud computer stopped or locked | **Yes.** No key anywhere on the machine |
| A CLI, or a package it installs, reading the database | **Yes.** Different Unix user, no sudo, no ptrace |
| Primnox servers (Render, Supabase) reading memory | **Yes.** They only ever relay or store ciphertext |
| Someone with root on the running, unlocked cloud computer, **including Primnox as the operator** | **No.** The key is in RAM while unlocked. This is the honest limit, and the reason for the "unlocked only while you are using it" wording |

Reduce the operator risk anyway: no operator SSH key pairs on user machines, no
SSM agent in the image, no IAM instance profile (RUNBOOK phase 3), and
CloudTrail on, so any change to a user's instance is logged.

## §7 Remove before the paid plan launches

`backend/primnox2/account/escrow.py` lets beta testers who opt in store their
recovery words where the operator can read them. The file itself says to
remove it before general availability: delete the module and its toggle, then
`DROP TABLE beta_key_escrow;`. The ₹299 plan's privacy wording is only true
after this is done.

## §8 Cost

$0 extra. SQLCipher is open source, keys never touch a paid key service (no
AWS KMS needed), and EBS encryption by default uses an AWS-managed key at no
charge.

Before launch, run `python backend/scripts/bench_sqlcipher.py` on a
`t4g.medium` and record the warm and cold search times in
`docs/cloud/TEST_REPORT.md`. Confirm that `sqlcipher3-wheels` has an aarch64
(ARM) wheel; if not, build SQLCipher from source in the image.

## §9 Tests

| Test | Pass when |
|---|---|
| Disk is ciphertext | With the PC stopped, mount the volume elsewhere: `memory.db` doesn't open without the key, and `strings` finds no marker text stored earlier |
| Key never on disk | Unlock, use memory, lock. Grep the whole disk (including swap, `/tmp`, logs and core files) for the key's hex and bytes: zero hits |
| Lock works | After Lock, idle timeout, stop and revoke, MCP calls return `VAULT_LOCKED` |
| CLIs can't reach the database | As user `primnox`: reading `/var/lib/primnox-agent`, ptrace on the agent, and reading `/proc/<agent>/mem` all fail |
| Relay sees nothing | Capture the relay's traffic during unlock: no key bytes, only sealed frames |
| Key pinning | Swap the agent's public key on the API: the client warns and doesn't send the key |
| Sync round trip | A memory added on the desktop appears on the cloud computer after unlock, and the reverse |
| Wrong passphrase | Unlock fails on the client; nothing is sent to the agent |
