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
- Settings on the PC lists the browsers using it (`GET /remote`, `connection.browsers`): one per link, by the name the browser gives
  itself in its sealed `hi`. That name is for the person to read, and proves nothing.
- Disconnect (`POST /remote/disconnect`) sends that browser a sealed `bye` before the link goes. The page then stays off, through
  a reload of the tab too (`sessionStorage`), until **Connect again** is pressed. Without the `bye` a closed link is a lost connection
  to the page, which gets over those by itself within a second. It is the page that keeps to it: signing the device out, or the
  switch, is what keeps somebody out.
- There are no pairing codes; the trade is that anyone who can sign in to the account can use a PC that has the switch on.

## The seal

Each link starts with a hello each way in the clear: a fresh P-256 public key and 16 random bytes. ECDH gives both
ends a secret; HKDF-SHA256 over it, salted with both nonces, gives one AES-256-GCM key per direction. The IV is a
counter and frames must arrive in order, so a frame replayed, dropped or moved from another link fails and the link
closes. Anyone who can only read traffic, the relay's logs included, sees nothing. The relay could place itself in the
middle of a hello; the account check is what stands against that, the same trust the rest of Primnox Web rests on.
`backend/tests/test_remote_control.py` and `frontend/tests/remote-control.test.ts` check one frame against each other.

## What stays on the PC

`remote/policy.py`, applied by the connector before a request leaves the link and by `app.py`'s middleware for the
remote origin: remote control itself, account and backup changes, the vault, exporting or importing model keys, and
anything that opens a window or sign-in page on the PC. Sockets: only `/ws` and a Code session's terminal.
Permissions (`always_ask`) still ask, in the browser.

## Staying connected

Both ends are out of reach of whoever is using them, so neither may need a restart or a reload to come back.

**The PC** (`connector.py`). Nothing that fails in a try, reading the sign-in included, ends the thread: it is tried again
after 1 s, then up to 60 s apart. "Nobody is signed in" is asked of the account's state, not guessed from a missing token,
which a PC started before its Wi-Fi hasn't got either. Its requests to `127.0.0.1` ignore a proxy set on the PC; the socket
to the relay uses it. A large frame goes out in pieces, so that pings get through between them, and one that was begun is finished
even when the browser it is for has gone: half a frame would block the line for every other browser.

**The browser** (`link.ts`, `backend.ts`). It pings the relay every 20 s and gives a silent connection up after 10 s, or 120 s
while a large answer is due. A PC that the relay lists again is tried at once, not at the next step of the back-off. A request made
within 20 s of losing a link waits for the next one. A tab that loads while the PC can't be reached waits at the start screen, under
the bar with its reason and the way back (`AccountGate.tsx`).

**The relay** (`relay.ts`) drops a socket that misses a ping, but not one that is sending, or that was just sent more than a
slow line carries in that time.

| Close code | Meaning | What the PC does |
|---|---|---|
| 4000 | A newer connection from the same PC took over | Waits 60 s, then asks with `standby: true` |
| 4001 | Never signed in | Tries again |
| 4002 | A sign-in it couldn't read | Tries again |
| 4003 | A web page this relay doesn't serve | Never sent to a PC |
| 4004 | The sign-in was refused, or was ended | Drops the token it holds and asks for a new one |
| 4005 | Too many connections on the account | Shows the relay's words and tries again |
| 4006 | Asked with `standby`, and another copy is on | Waits 60 s and asks again |

`standby` is what keeps two copies of Primnox on one PC from replacing each other in turn. A relay from before it takes the
waiting copy as a new one, so there they still swap once a minute.

## Trying it on one machine

1. `npm run dev:relay -- --any-token` in `web/server` (every token is one made-up account; never in production).
2. The backend with `PRIMNOX2_REMOTE_SERVER=http://127.0.0.1:8788`, then turn on remote control in Settings.
3. The web mock (`npm run dev:web-mock`) with `VITE_RELAY_BASE=http://127.0.0.1:8788` in `frontend/.env.webmock.local`.
