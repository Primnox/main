# Primnox Web

Primnox in a browser: the desktop app's own screens, with an engine that runs in the page, and a server that stores what the
browser has sealed.

| Folder | What it is |
|---|---|
| `../frontend/` | The interface and the engine in the page (`src/web/`), built with `npm run build:web` |
| `client/` | What the engine is made of: sign-in, encryption, the vault, the model adapters. Imported from source; it has no page of its own |
| `server/` | The service on Render: sealed records, sync, beta keys, admin, the documentation, and the relay for remote control |
| `supabase/migrations/` | The database, in order |
| `deploy/` | Steps for moving attachments to Cloudflare R2, and a ping that keeps a free server awake |

How it works is in [`docs/WEB_CHAT_ARCHITECTURE.md`](../docs/WEB_CHAT_ARCHITECTURE.md), the rules it keeps to are in
[`docs/ARCHITECTURE_WEB.md`](../docs/ARCHITECTURE_WEB.md), and remote control is in
[`docs/remote-control.md`](../docs/remote-control.md).

## Run it

```bash
cd frontend
npm install
npm run dev:web-mock      # http://localhost:5273, with a stand-in for Supabase and the server: any email and password sign in
npm run dev:web           # against the real ones: put the values of web/client/.env.example in frontend/.env.web.local
```

```bash
cd web/server
npm install
npm run dev               # needs a Supabase project and web/server/.env (see .env.example)
```

## Test it

```bash
cd web/client && npm install && npm test
cd web/server && npm test
cd qa/web     && npx playwright test      # the built app in real browsers, against a rig of its own
```

## Set it up

1. **Supabase**: a new project with email sign-in. Apply `supabase/migrations/` in order. Note the project's address, its anon
   key and its JWKS address.
2. **Render, the server**: a web service from `web/server`, with the values in `server/.env.example`. It checks the database's
   certificate and doesn't start when that isn't right. For Supabase there is nothing to set; `DATABASE_CA_CERT` is for a
   database elsewhere, or for the day Supabase changes its authority. Leave `sslmode=` out of `DATABASE_URL`.
3. **Render, the app**: a static site from `frontend`: `npm ci && npm run build:web`, publish `dist-web`, with the values in
   `client/.env.example`. Under **Headers**, add path `/assets/*`, name `Cache-Control`, value
   `public, max-age=31536000, immutable`: those files never change under the same name, and without it a browser asks for
   each of them again on every visit.
4. **A copy every night**: `deploy/backup.md`. The chats are in this one database and nowhere else, so do this before anybody relies
   on it.
5. The address people sign in at goes into the server's `CLIENT_ORIGIN` and into Supabase's redirect addresses.
