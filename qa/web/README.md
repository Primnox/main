# Primnox Web stress tests

Drives the real web build in a real browser against a local stand-in for Supabase,
Render and OpenRouter (`rig/server.ts`), so it can be broken on purpose. No real
account, no cost, nothing leaves this computer.

```bash
npm install && npx playwright install chromium firefox webkit
npm run build:app          # builds frontend/ pointed at the rig; again after each change
npx playwright test        # everything; --project=chromium -g "NET-" for a part
node report.mjs out/report.html out/results.json
```

- `[[marks]]` in a message steer the fake model: `[[slow:200,20]]`, `[[cut:40]]`, `[[hang]]`, `[[status:429]]`… (`rig/server.ts`, `model()`).
- `person.fault('records', { status: 500 })` breaks one server route for one person.
- `/records` is checked by the real server's own `validateBatch`.
- `freeze.spec.ts` needs Microsoft Edge: Playwright's Chromium runs sandboxed frames in the page's process.
- `findings.json` is what `report.mjs` lists as found and fixed.
