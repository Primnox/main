# Primnox

A local-first AI desktop app: a Tauri shell, a React + Fluent UI v9 frontend, and a
Python (FastAPI) backend on `127.0.0.1:4109`. Windows is the main target; Linux and
macOS build but lack some pieces (desktop control, terminal, the Windows sandbox).

## Layout

| Path | What it is |
|---|---|
| `frontend/` | The app UI (Vite, React 18, Fluent UI v9, Griffel `makeStyles`). `src/app/` screens, `src/lib/crs.ts` the API client and event reducer. |
| `frontend/src-tauri/` | The desktop shell (Rust): windows, updater, native browser. |
| `installer/` | Primnox Setup, the window people download: it asks, then runs the signed installer and fetches the models (Rust, plain HTML in `ui/`). `cargo test` there. |
| `packages/ui/` | Shared components (`@primnox/ui`), imported from source. Includes the icon family in `src/icons/`. |
| `backend/primnox2/` | The service: `app.py` routes, `kernel/scheduler.py` turns and failures, `context/` the prompt, `models/` providers and routing, the three small models read with numpy (`small_bert.py`, `small_deberta.py`: no PyTorch) and the one that hears videos (`hearing.py`: whisper.cpp, in a program of its own), `memory/`, `tools/`, `sandbox/`, `artifacts/`, `coding/` (Code sessions), `agenda/` (calendar, reminders), `todos/`, `integrations/`, `account/` (sign-in), `sync/` (the same chats and memory on Primnox Web). `backend/sdl/` makes a synthetic life to test memory with. |
| `backend/tests/` | pytest. `frontend/tests/`, `packages/ui/tests/`: vitest. |
| `design-system/` | The icon family: `icons/FAMILY.md` is its contract, `icons/specimen/` its drawings and generators. |
| `documentation/` | The documentation site: `pages/*.md`, built by `build.mjs`. Tools, settings, shortcuts, commands, tuning and routes are written from the code (`reference.py`, `build.mjs`); a new tool or setting needs words in `tool_words.py` or `settings-words.json`. |
| `docs/` | Specs, audits and `todo.md`, the one list of what is open. `docs/claude-parity.md` maps the Claude-app research to Primnox. A finished plan or tracker goes: git keeps it. `.planning/` holds the specs code cites. |
| `web/` | Primnox Web's server, database and the parts under its interface (`web/client`: sign-in, encryption, vault, model adapters). The interface and the engine in the page are `frontend/`, `src/web/`. |
| `website/` | The public marketing site (static). |

`DESIGN.md` describes the visual language (fluid, one periwinkle accent `#8E95E1`,
dark first, light supported). `CHANGELOG.md` keeps an Unreleased section.

## Commands

```bash
# frontend (from frontend/)
npm install
npm run dev            # Vite on :5273 (needs the backend for data)
npm run tauri:dev      # the desktop app
npx tsc --noEmit       # typecheck: run after every frontend change
npx vitest run         # tests (also in packages/ui/)

# backend (from backend/)
pip install -r requirements.txt    # requirements-models.txt too, to check the small models against PyTorch
python run.py          # serves on 127.0.0.1:4109
python -m pytest -q    # fast suite; `-m computer` runs the Windows desktop tests
```

On Linux a handful of backend tests fail by design: they need PowerShell, Windows
install folders, `C:\` paths or `bubblewrap`. Anything else failing is real.

## Conventions

- **Words people read.** Errors and notices are sentences that say what happened and
  what to do next ("That chat no longer exists. It may have been deleted."). Never send
  a raw exception, a quoted internal id or a bare name as an HTTP `detail`: the frontend
  shows `detail` as-is. Model-facing tool results may keep ids.
- **Comments explain why**, often with the measurement or bug behind a choice. Keep
  that style; don't strip existing ones.
- **Icons** come from the Primnox family (`PnxSearch`, `PnxCopy16`, `PnxCheckCircleFilled`…),
  never `@fluentui/react-icons` icons or lucide. `packages/ui/src/icons/index.tsx` is
  generated: change drawings in `design-system/icons/specimen/make_specimen.py`, then run
  `make_specimen.py` and `make_icons_tsx.py`.
- **Styling** through Fluent tokens and `makeStyles`; corner radii on the 4/8/12/16/24/pill scale.
- **Settings search**: a new setting gets an entry in `frontend/src/app/settings/settingsIndex.ts`,
  and its file must be listed for its tab in `frontend/tests/settings-search.test.tsx`.
- **Slow work off the event loop**: heavy work in an `async def` route goes through
  `run_in_threadpool` (or make the route a plain `def`).
- Add or update a test with each change; run typecheck and the touched tests before committing.
- **Docs move with the change.** Something a user can see or do differently gets its words in
  `documentation/pages/` (and in `skills/primnox-help/SKILL.md` when the app should know it), then
  `python documentation/reference.py` (with the backend's venv) and `node documentation/build.mjs`;
  commit the rebuilt `web/server/docs-site/`. A `CHANGELOG.md` line under Unreleased too.

## Invariants: do not weaken

- **Artifacts** run in a sandboxed iframe (`allow-scripts allow-forms`, never
  `allow-same-origin`) with a CSP that blocks all network (`packages/ui/src/components/ArtifactFrame.tsx`).
  Libraries, saved data, downloads and Escape go through the shims there, not by loosening it.
- **Local never falls back to cloud.** `models/routing.py` keeps a local session's
  fallbacks on-device; `gateway.is_local_url` judges the parsed host. The Privacy
  Mirror is off until somebody asks for it (`settings.service.mirror_on`, the owner's decision of 2026-12-30); who had it on by itself
  keeps it (`storage/db.py` `_m019`). With it on, off-device requests pass it, but for a Code session's own (`gateway._is_code_session`,
  the owner's decision of 2026-12-22): chats, and memory's reading of any conversation, always do; a picture the person attached is refused
  with a sentence (`gateway._refuse_pictures`), never dropped unsaid, and a document's pages aren't drawn for a hosted model at all (`context/images.py` `may_look`); and without the Mirror's model nothing goes out,
  unless the person chose to go without it (`models/parts.py`).
- **Keys stay with their host.** The redirect handler in `models/gateway.py` drops key
  headers on a cross-host redirect; profile import never moves a saved profile to another host.
- **Web fetches** (`integrations/net.py`) reach only public addresses and connect to the
  address that was checked (DNS rebinding).
- **Memory never keeps** card, bank or ID numbers, passwords or keys, criminal history or
  immigration status (`memory/never_save.py`). A replacement outside the user's own folder
  must name the person it changes (`memory/agent.py`).
- **What it learned about the person** (`memory/likes.py`, `memory/lately.py`): once settled, only their own words or a
  click change it, and one chat never settles anything. Nothing from incognito or with memory off. "Forget X" and "don't save this"
  hold for old chats too, and "never mention X" by code, not by asking the model (`memory/kept_out.py`). A lasting fact ends only
  on the person's own quoted words, after a second look, with an Undo (`lately._checked`, `_change`); that somebody died is
  never read out of "gone" or "left". What lasts is noticed without being asked
  (`memory/lasting.py`), on their own quoted words and a second look. No model's reading of a chat counts on its word alone: `memory/grounded.py` holds it against
  the person's own words (a small local model needs that most), and `tests/test_memory_reads.py` replays 79 good answers that have
  to come through unchanged. Somebody who sounds as if they don't want to go on gets no style notes at all
  (`cognition/moment.py` `low`).
- **The web's memory** (`frontend/src/web/memory/`) goes by the same prompts, lists and patterns, written by `scripts/web_memory.py`: run it
  after a change to `memory/lasting.py`, `grounded.py`, `never_save.py` or `lately.py`. Facts leave the browser only sealed, and to the model.
- **Nobody takes another's place** (`cognition/side_by_side.py`): a second daughter, friend or allergy retires none that is known,
  whoever judges it, and a word with two meanings (Ruby, Swift) is a tool only where one uses a tool.
- **What is off stays off, what is local stays local**: a chat with memory off is never found or read, also as a copy, moved, or left
  over from a project; a chat held with a model on this PC is not read by a hosted one later (`oneshot.stays_here`). "Never mention X"
  takes an order for good (`memory/leave_alone.py`) and is listed on the Memory screen.
- **Whose words** (`chat/guest.py`, `memory/whose_words.py`, `memory/at_work.py`): who says that they aren't the owner is a guest, from
  whom nothing is learned and to whom nothing remembered is shown. What stands only in a file, on a page or in a tool's result is kept
  only when the person asks, says that it is theirs, or says yes to a reply that offered to remember just that (`whose_words.answered`). A Code session goes out unscrubbed, so its prompt gets what bears on the work,
  never the life around it.
- **Over, renamed, forgotten**: a thing ends only by name (`cognition/over.py`), and a wish ends nothing. Somebody with a new name is one
  person (`memory/renamed.py`). "Forget X" takes all of it and nothing else (`memory/forgetting.py`), and after 30 days no word of it
  is left anywhere in the database (`memory/erasing.py`): a new table or log that copies a memory's text has to be cleared there too.
- **A person's message goes first** on a local model: background work passes `background=True` and gives way (`models/oneshot.py`).
- **A chat's own words** (`chat/told.py`): whoever reads a chat (the prompt, `context/compaction.py`, memory, search) reads the
  answers given on question cards and the notes sent meanwhile too, through `told.TEXT` or `told.in_chat`, never bare `messages.text`.
- **Permissions**: tools marked `always_ask` (control a window, launch an app, run a Code
  command) ask whatever the auto-approve setting says. The one exception is a Code session the
  person put in Auto: its commands run, but those `coding/command_risk.py` stops still ask, as do
  project `ask` rules. What it doesn't stop for by the owner's decision of 2026-12-29 (`coding/command_plain.py`): what harms nothing, what
  Rewind can bring back because a copy is kept first, a package npm says is widely used, a push of a branch of its own to the project's own
  remote (never `main`, never by force there), and what the person asked for in that request. Keys, what others see unasked, what can't be
  taken back and code that came in unasked always ask. Auto is never a default, and nothing but the person switches it on. Outside a Code session model code runs only in the sandbox,
  or is refused unless `PRIMNOX2_ALLOW_UNSANDBOXED=1`. A Code session has none (the owner's wish of 2027-01-01, `coding/own_python.py`): what runs there is a command
  in the project, asked about as any other.
- **The browser beside a Code session** (`coding/browser.py`): a throwaway profile, never the person's own. On a site that isn't on this
  computer every click, key or word asks, in Auto too (`ToolSpec.asks`); passwords and cards there are typed by the person only. Primnox's own
  address is never opened, and a site can't send the browser to this computer or its network, but back to an app opened here.
- **Another agent in a Code session** (`coding/antigravity.py`) runs unmodified, as itself, and never as a plain model: its maker's
  terms (`settings/cli_connections.py` `plan_refused`). Every write and command it makes is asked of Primnox, by `_own_rules`, and
  answered by the session's mode, the project's rules and the person; one made unasked stops the turn. It isn't started while a
  project brings hooks or servers the person hasn't said yes to (`coding/engine_trust.py`). It gets a key to
  `coding/shared_memory.py` for its session, which only reads memory, and never `local_key.py`'s.
  Claude Code (`coding/claude_code.py`) runs headless on the person's own API key only: with a Claude plan Anthropic must approve it
  first (`PLAN_APPROVED`). The key reaches it through a file that is gone before its first command, never through its environment.
  In the terminal (`coding/pty.py`) it is started as published, with no flag of ours.
- **Skills by others** (`skills/finder.py`, `skills/elsewhere.py`): from the known collections, or a repository whose link the person gave in their own words
  (`given`), never one from a page or a file. The card shows all that is saved, the scripts' text too. Adding runs nothing; a script runs only in a Code
  session and asks each time, in Auto too. A packed file inside is refused.
  The 144 that come along (`skills/others/`) are as their authors wrote them, by `scripts/outside_skills.py` and never by hand (Trail of Bits' licence
  wants every change said); they are outside text like any other: quiet, their scripts ask each time, and Primnox's own go first.
- **REA** (`coding/rea.py`, `rea.json`): morluto's, unmodified, at one version by its SHA-256 (`scripts/rea_files.py` moves it). Only the tools `rea.json` lists
  under `reads` work without a question, inside the session's folders and in its own browser; one that isn't listed there always asks.
- **Incognito** chats write nothing: no artifacts, uploads, memories or drafts, and `assets.ingest_bytes` refuses their files
  before the first byte. What a tool brought back is held in memory for its turn (`tools/results.py`), in every chat; a long one kept
  as a file goes with its chat (`assets.drop_scratch`). There is one database, `primnox.db`: a second file would be outside the
  encryption and what "forget" and "delete" reach.
- **What is counted of incognito** (`account/reply_stats.py`, `web/server/src/admin.ts` `/telemetry/incognito`, the owner's decision of 2026-12-31): that a
  reply came, the model's public name, its times and how it ended, added to a day's totals. Never a word, an account, a chat, a time of day or a line in the
  server's log. The chat's first screen and the terminal say so before anything is written, with the way to stop it.
- **What Primnox's team can do to every copy** (`web/server/src/controls.ts`, `account/controls.py`, `app/teamSaid.ts`, the owner's wish of 2026-12-31): show a
  sentence, without an address in it, and let "sync" or "credits" rest. Nothing else is ever read from there: no setting, command, link or text for the model. A part
  that rests loses nothing. Admins only, each change in the log. `health.ts` keeps an error by its route in the code and never somebody's words.
- **A shared chat's key never goes to the server** (`lib/shareChat.ts`, `web/server/src/shares.ts`, the owner's wish of 2026-12-31): it is in the link after the "#", in
  `share_keys` on the PC and in the web's sealed settings. `admin_proxy.py` and `web/backend.ts` name each thing they pass on. Only a report hands a key over, and says so.
  Only what was said is in a copy: no file, file's name, step, thinking, memory or account. The server keeps only what looks sealed, or it would host anybody's page. The
  page others see (`web/SharedChat.tsx`) starts before sign-in and draws a stranger's words: nothing in it may run, load by itself or ask for anything.
- **The terminal gets words only** (`said_safely.py`, the owner's CLI of 2026-12-31): whatever isn't the client's own goes through `clean` before it is shown, in `cli.py`
  (`escape`, `Term.text`) and in `tui/`: a reply, a tool's result, a title, a path. A permission is never answered by a key meant for the message box
  (`tui/parts.py` `Ask`), and only http(s) links open. `cli.py`, `tui/` and `on_path.py` import nothing of the engine (`test_cli_is_small.py`). The `PATH` is changed by
  `on_path.py` and never by NSIS, which cuts long ones off.
- **No backup of its own**: the one to GitHub was taken out by the owner's decision of 2026-12-30. `account/former_backup.py` tells who had it
  where their copy is, once. The web server's went the same day: what is kept on the web is on Primnox's server only. The database
  itself is never uploaded, sealed or not.
- **The same chats on the web** (`backend/primnox2/sync/`, the owner's decisions of 2026-12-30 and 31): chats, projects, artifacts and facts are in the
  person's own store on Primnox Web, record by record, sealed as a browser seals them, and on the PC. It is told once, with who could open it, before
  anything goes, and nothing goes until they go on from there (`OnTheWeb.tsx`, `sync/choice.py`); keeping them on the PC stays possible, and an earlier no is a no. `sync/shape.py` decides what goes: never incognito, a chat a model on this PC answered in or what was learned
  there, a Code session, or a file's bytes. What arrives passes memory's gates like anything else (`sync/arrive.py`), and counts as taken
  only once it is written down. The later change stands,
  a deletion goes both ways, but not over words the other side never saw, and many chats gone at once are asked about. A new table that holds
  something of a chat needs its trigger in `schema.sql`.
- **A model's Python on the web** (`frontend/src/web/python/`, the owner's wish of 2026-12-31) only makes files, and only in the box: a frame with `allow-scripts` and
  never `allow-same-origin`, a policy of `default-src 'none'`, a worker in it. This site's origin holds the vault's key, so nothing a model wrote runs on it. The
  script gets the chat's files it names and no others. `frontend/tests/python-box.mjs` tries to get out: run it when `box.ts` changes (`docs/ARCHITECTURE_WEB.md` §13).
  On Lambda (`web/machine/lambda`, 2027-01-01) the same, for whoever chose it: nothing goes before they were asked (`python/where.ts`), the function keeps its tenant
  isolation, no way out, a role that may do nothing and no log, and the server signs for a fingerprint and never sees the script. `test_handler.py` tries its walls.
- **The vault is never written over by a new one** (`web/client/src/vault/remote.ts`, `POST /vault`): it holds the key of all an account's chats. Only the
  server's own `null` means there is none, never an error or an odd answer; a first one says `create`, and is refused where there is one.
- **Remote control** (`backend/primnox2/remote/`, `web/server/src/relay.ts`): a browser reaches a PC only on
  the same account and while the PC's switch is on; the relay carries only sealed frames; `remote/policy.py` keeps
  the account, vault, key export and the switch itself on the PC (`docs/remote-control.md`).

## graphify

If `graphify-out/graph.json` exists, use it for codebase questions before raw search:
`graphify query "<question>"`, `graphify path "<A>" "<B>"`, `graphify explain "<concept>"`.
Use `graphify-out/wiki/index.md` for broad navigation and `GRAPH_REPORT.md` only for
architecture reviews. After changing code, run `graphify update .` (AST-only, no API cost).
