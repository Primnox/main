# Remote control: Primnox Web using your PC

A browser signed in to Primnox Web can use any of the same person's PCs that has
remote control switched on: the tab becomes that PC's own Primnox, answered by it.

## The pieces

| Where | What |
|---|---|
| `web/server/src/relay.ts` | The relay, at `/relay` on the Web server's port. Signs each socket in with its Supabase token (in the first message, never the address), lists an account's online PCs to that account's browsers, and carries frames on a link between a browser and a PC of the **same account**. Stores and logs nothing but counts. One server instance (Render today); two would need a shared channel. |
| `backend/primnox2/remote/` | The PC's side. `connector.py` keeps one socket to the relay while the switch is on and someone is signed in, and makes each request it receives against `127.0.0.1:4109` with the origin `primnox-remote://localhost`. `policy.py` says what a browser may not ask. `routes.py` is `/remote`, for Settings on the PC. |
| `frontend/src/web/remote/` | The browser's side. `link.ts` (relay socket, sealed links, tunnelled sockets), `backend.ts` (the page's backend while using a PC: every `fetch` and `WebSocket` of the interface goes to the PC unchanged), `seal.ts`, `using.ts`, and the screens (`YourPcsSection`, `RemoteBar`). |
| `frontend/src/lib/platform.ts` | `IS_REMOTE`, read at load: a tab using a PC is the desktop interface (`IS_WEB` false), still a browser (`IN_BROWSER` true). Switching in or out reloads. |

## Who gets in

- The relay links a browser only to a PC signed in to the same account (the account comes from the verified token).
- The PC is reachable only while **Settings › Account › Remote control** is on. Off closes every link.
- There are no pairing codes; the trade is that anyone who can sign in to the account can use a PC that has the switch on.

## The seal

Each link starts with a hello each way in the clear: a fresh P-256 public key and 16 random bytes. ECDH gives both
ends a secret; HKDF-SHA256 over it, salted with both nonces, gives one AES-256-GCM key per direction. The IV is a
counter and frames must arrive in order, so a frame replayed, dropped or moved from another link fails and the link
closes. Anyone who can only read traffic, the relay's logs included, sees nothing. The relay could place itself in the
middle of a hello; the account check is what stands against that, the same trust the rest of Primnox Web rests on.
`backend/tests/test_remote_control.py` and `frontend/tests/remote-control.test.ts` check one frame against each other.

## What the relay will hold

It keeps frames in memory only while they pass, and the server has 512 MB for everybody, so each way to leave something
there has a limit (`relay.ts`, tested in `relay.test.ts`):

- **Not signed in:** 64 KB sent and 10 seconds. Past 1,000 such sockets the oldest is closed for each new one.
- **A message begun and not finished:** 32 MB for an account, 48 MB for all. Past that the oldest is closed.
- **A frame waiting for an end to read it:** the same two limits; past the second, whoever leaves most unread is closed. From
  64 KB up nothing more is read from the sender until the frame has left, so a slow end slows the other down. One that leaves it
  for 15 seconds is closed, and reconnects by itself.
- **Messages a second:** 2,000 for an account, a large one counting once for each 16 KB. Past that its sockets are read more slowly;
  nothing is lost.

A limit that only refuses is one more thing to fill, so a full one makes room out of what has been there longest. The limits
here and in `inflight.ts` (uploads and answers) share those 512 MB: raise one, lower another.

## What stays on the PC

`remote/policy.py`, applied by the connector before a request leaves the link and by `app.py`'s middleware for the
remote origin: remote control itself, account and backup changes, the vault, exporting or importing model keys, and
anything that opens a window or sign-in page on the PC. Sockets: only `/ws` and a Code session's terminal.
Permissions (`always_ask`) still ask, in the browser.

## Trying it on one machine

1. `npm run dev:relay -- --any-token` in `web/server` (every token is one made-up account; never in production).
2. The backend with `PRIMNOX2_REMOTE_SERVER=http://127.0.0.1:8788`, then turn on remote control in Settings.
3. The web mock (`npm run dev:web-mock`) with `VITE_RELAY_BASE=http://127.0.0.1:8788` in `frontend/.env.webmock.local`.
