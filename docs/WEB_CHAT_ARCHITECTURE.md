# Primnox Web: how it is put together

Rewritten 2026-12-24 to what runs. The rules it keeps to (what the server may see, who holds which key, code run on the
web only to make files) are in [ARCHITECTURE_WEB.md](ARCHITECTURE_WEB.md); this replaced that paper's event log.

## One interface, two engines

Primnox Web is the desktop interface (`frontend/`), built with `--mode web`. It talks to its engine in two ways only:
`fetch` to `lib/crs.ts`'s `API`, and one WebSocket at `${API}/ws`. The web build points `API` at an address that doesn't
exist, and `frontend/src/web/backend.ts` answers both in the page, with the desktop's routes and shapes. A route it doesn't
have answers 501 with a sentence, which the interface shows. `lib/platform.ts` `IS_WEB` hides what isn't true on the web:
Code (D10), the Privacy Mirror (D7), subscriptions, routing and guides.

Render builds `frontend` with `npm ci && npm run build:web` and serves `frontend/dist-web`. From `web/client` it takes the
parts below the interface: sign-in, encryption, the vault and the model adapters.

## The engine in the page

`frontend/src/web/engine/` (Engine, Session, io, seal), with `web/server/src/records.ts` and migration `0005_records.sql`:

| | How |
|---|---|
| A reply | The browser asks the model itself, with the person's own key or the beta's capped one. Nothing waits for Primnox's server. |
| What is stored | One sealed row per turn, chat or settings, replaced in place: about 0.5 to 2 KB an exchange. The server never parses one. |
| Order | Each person has a counter of their own, so nobody waits for anybody else. |
| Requests | Two an exchange: the turn with the chat's title, then the finished turn. |
| Opening the app | Sealed rows are kept in IndexedDB. Only what changed is fetched, and only titles are opened: 2,000 chats in about 70 ms. |
| Other devices | Words in progress go over a sealed broadcast that is never stored, and a "changed" ping says when to fetch. |
| Offline | An outbox in IndexedDB, sent again with growing pauses. |
| Files | Sealed in the browser, kept in Supabase Storage or in Cloudflare R2 (`web/deploy/r2.md`). |

The passphrase is apart from the sign-in password, and optional. Without one the vault opens with a built-in passphrase:
sealed and stored sealed, but Primnox could open it (`engine/session.ts`). The app and the documentation say so.

## The person's PC

Since 2026-12-30 the desktop app is one more device on the same store (`backend/primnox2/sync/`), after a yes of its person. Nothing
of the server or of the record's shapes changed for it.

| | How |
|---|---|
| The key | It opens the vault as a browser does, or makes the standard one for an account that has none. A passphrase of their own is asked for once; the key is in the PC's keychain until they sign out. `frontend/tests/pc-sync-seals.json` holds both sides to one format. |
| What changed here | Triggers in `storage/schema.sql` write the id of each changed record into `sync_log`, whoever changes it. What is applied from the web runs into the same log, and is seen there to say what the account says already. |
| What goes | `sync/shape.py` makes the web's record of it, or says that it stays: incognito, Code sessions, chats a local model answered in and what was learned there. Never a file's bytes. |
| What comes | `sync/arrive.py`: projects, chats, turns, artifacts, facts, then deletions. The later of two changes stands. A turn both numbered the same comes after. A fact both learned becomes one, by a rule that two PCs agree on without asking each other. |
| Deletions | Both ways. Not over words the other side hadn't seen, nor a chat that went on with a local model; and ten or more at once, a quarter of all chats, are asked about. |
| When | The log every 2 seconds, the server every 20 while in use, every 2 minutes otherwise, and at once on a "changed" ping (`sync/live.py`). |
| Memory | A turn from the PC says `origin: 'pc'`, and the web's memory doesn't read it; one from the web counts as read on the PC. So nothing is learned twice in other words. |

## One model

Every message on beta credit goes to DeepSeek V4.1 Flash (`web/client/src/model/testerCredit.ts`). Until 2026-12-18 a
router picked one for each message; that is gone, and saved profiles move over.

## Memory

Since 2026-12-30 (`frontend/src/web/memory/`), under the desktop's own prompts, lists and patterns, which `scripts/web_memory.py`
writes over:

- A chat in which the person says something of themselves is read once more when it has gone quiet, by its own model: one or two
  short requests a chat, not a second call after every turn.
- What may never be kept (`memory/never_save.py`) is checked in the browser before anything is sealed, with the same cases.
- One sealed row a fact, in the same store as the chats. All of them are opened in memory: 2,000 are about 200 KB. There is no
  embedding model, which would be a download of 25 to 90 MB, or one more company told everything.

## Files a reply makes

`frontend/src/web/python/`. The model is told (`web/machine/prompt.txt`) to put a Python script between `<make-files>` tags. `script.ts` takes it out of the
reply as it streams, `backend.ts` `runScripts` runs it when the reply is whole, and `keepMade` seals what came of it like an attachment and puts it under the
reply. A script with an error is sent back with what it printed, once. The scripts of the last two such replies stay in what the model reads, so that "make it
blue" changes what is there. `index.ts` fetches what the script imports and no more, and `box.ts` is where it runs (ARCHITECTURE_WEB §13).
`python/lock.py` pins versions; `python/plugin.mjs` puts them in the web build, as `/py/`, and never in the desktop's.
