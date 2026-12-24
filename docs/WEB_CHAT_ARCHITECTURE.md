# Primnox Web: how it is put together

Rewritten 2026-12-24 to what runs. The rules it keeps to (what the server may see, who holds which key, no code run on the
web) are in [ARCHITECTURE_WEB.md](ARCHITECTURE_WEB.md); this replaced that paper's event log.

## One interface, two engines

Primnox Web is the desktop interface (`frontend/`), built with `--mode web`. It talks to its engine in two ways only:
`fetch` to `lib/crs.ts`'s `API`, and one WebSocket at `${API}/ws`. The web build points `API` at an address that doesn't
exist, and `frontend/src/web/backend.ts` answers both in the page, with the desktop's routes and shapes. A route it doesn't
have answers 501 with a sentence, which the interface shows. `lib/platform.ts` `IS_WEB` hides what isn't true on the web:
Code (D10), the Privacy Mirror (D7), subscriptions, OmniRoute, routing and guides.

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

## One model

Every message on beta credit goes to DeepSeek V4.1 Flash (`web/client/src/model/testerCredit.ts`). Until 2026-12-18 a
router picked one for each message; that is gone, and saved profiles move over.

## Not there: memory

The web app remembers nothing between chats. If it ever does, this is what the design came to in December:

- The model gets one tool, `remember`, and the reply that saves something is the only request there is. No second call after
  every turn, which would double the cost of each.
- What may never be kept (`memory/never_save.py`) is checked in the browser before anything is sealed, with the same cases.
- Facts are found by keywords, over all of them opened in memory: 2,000 are about 200 KB. An embedding model would be a
  download of 25 to 90 MB, and a provider's would tell one more company everything.
- The facts put before the model stay the same for a whole chat, new ones at the end. A list that changes with every message
  breaks the provider's cache.
