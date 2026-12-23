# Primnox Web stress tests

Drives the real web build in a real browser against a local stand-in for Supabase,
Render and OpenRouter (`rig/server.ts`), so it can be broken on purpose. No real
account, no cost, nothing leaves this computer.

```bash
npm install && npx playwright install chromium firefox webkit
npm run build:app          # builds frontend/ pointed at the rig (a run does it again when the app changed since)
npx playwright test        # everything; --project=chromium -g "NET-" for a part
node report.mjs out/report.html out/results.json
```

- `[[marks]]` in a message steer the fake model: `[[slow:200,20]]`, `[[cut:40]]`, `[[hang]]`, `[[status:429]]`… (`rig/server.ts`, `model()`).
- `person.fault('records', { status: 500 })` breaks one server route for one person.
- `/records` is checked by the real server's own `validateBatch`.
- `freeze.spec.ts` starts Chromium with site isolation on, as real browsers have it.
- A change to the sign-in page is one edit here: `emailBox` and `signInForm` in `rig/fixtures.ts`.
- `findings.json` is what `report.mjs` lists as found and fixed.
- `CHROMIUM=/path/to/chrome` uses a browser that is already there instead of Playwright's own download.

## Other runs

| What | How |
|---|---|
| Every menu, dialog and state, photographed and measured | `STATES=1 npx playwright test -c look.config.ts` |
| A film of the app | `FILM=1 npx playwright test -c look.config.ts` |
| Where the time goes when a message is sent | `PROF=1 npx playwright test -c look.config.ts` |
| The desktop app on its real Python service, in a throwaway data folder | `PY=<python> npx playwright test -c desk.config.ts` |
| What a page a model wrote can send out, that its libraries still work, and that every film plays | `npx playwright test -c leaks.config.ts` |
| Random clicks, keys and typing, looking for crashes (`SEED=n` repeats one) | `MONKEY=9 npx playwright test -c look.config.ts` |
