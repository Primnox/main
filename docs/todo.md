# To do

2026-12-25. One list of what is open, in order, with where each comes from. The reasons are in `docs/research-map.md`
(sixteen areas) and `docs/inference-audit.md` (tokens and cost). Move a line to the CHANGELOG when it ships.

## Next

00. **2.0.0-alpha.7.3 on GitHub** (2026-12-31). It is on Cloudflare, signed. On Primnox/public it is still a draft with the installer: it needs
   `Primnox-Setup.exe`, `latest.json` for GitHub and the notes, then `--draft=false --latest` (`docs/releasing.md`, steps 5 and 6). A cloud session may not
   change releases, so from a PC. Until then copies up to alpha.4, which ask GitHub alone, are offered 7.2. Also open: four tests in
   `test_memory_lasting.py` fail on Linux when others ran before them in the same process, and pass alone and on Windows.
0. **The signing key.** Without it neither updates nor Primnox Setup take a new version, and people install each one by hand.
1. **A release.** Everything under Unreleased in the CHANGELOG is in no download yet: `docs/releasing.md`, on a Windows PC.
2. **Real-model test set.** The checks run on 2026-12-21 (deck, CSV, 84-slide deck, picture, PDF, data, app, memory, web,
   Code fix, `!` command) as a repeatable script with expected outcomes. Paid: run only with a yes.
3. **Downloads on Cloudflare as well as GitHub.** Updates and the memory search models from Cloudflare first, GitHub or
   Hugging Face second, each file held against a fixed hash. The Mirror's model comes as Primnox first opens: nothing goes out
   unprotected while it is fetched. `primnox.tech` isn't on Cloudflare, so the address is a `workers.dev` one.

## To plan first

- **Claude Code on a Claude plan.** It works in a Code session on an API key (`coding/claude_code.py`). A plan needs Anthropic's
  approval first (code.claude.com/docs/en/agent-sdk/overview: "Unless previously approved…"). With their yes in writing:
  `PLAN_APPROVED`, then try its sign-in, its question cards and its other tools, which `--bare` hasn't got.
- **Claude Code on Windows, with a real key.** Tried on Linux with the real program (2.1.358) and a scripted model. To do on a PC: one
  session in each mode, the key helper (`findstr`), and the terminal tab.
- **Antigravity with a real plan.** Everything but the sign-in and a real model's replies was tried with the real program (1.6.4)
  on Linux. To do on a Windows PC: sign in, one session in each mode, and a command in its own sandbox.
- **Codex by OpenAI's own way in.** "Sign in with ChatGPT" is "for open-source and locally hosted apps", and nobody has to register;
  "paid or remotely hosted" ones ask first (developers.openai.com/siwc/token-sharing-open-source, read 2026-12-28). The desktop app is
  free and local but not open source (BUSL 1.1), so ask whether that fits. Primnox still runs `codex exec`.

## Then

- **A guide in front of the conversation costs the cache once.** When a message calls up another of Primnox's guides (`skills.select`),
  it is put into the instructions (`kernel/scheduler.py` `preamble`), so all of the conversation after it is bought again at full
  price: once for each change of subject, as follow-ups keep it (`skills.carried`). Found 2026-12-29. Beside the message it belongs to
  it would cost nothing, but whether models follow it as well there has to be measured first.
4. **The rest of the November branch** `claude/cool-ramanujan-jbjy7z`: a board, "save to Desktop, Documents or Downloads" and
   marks on documents that disagree. Its reminders and tasks are on `main` in another form since 2026-12-25.
6. **The Web server's first event log.** Nothing calls `/conversations/:id/turns`, `/turns/:id/*` and `/replay`
   any more. Take them out of `web/server/src/routes.ts`, with `events.ts` and `watchdog.ts`, at the next deploy.
6a. **A page just opened beside a chat can lose a click.** Two clicks right after it appears count as one, about one time in four
   (`qa/web` EX-027, 3 of 12 and 4 of 12, 2026-12-30, with and without that day's branches). Not known yet: whether the first click
   goes nowhere while the panel comes in, or the page starts again and forgets it.
7. **Outcomes per turn.** Tests passed, the person corrected it, retried: recorded, so cost per verified outcome can be
   measured.
8. **Task state in compaction.** Goal, decisions, files changed, errors, open work kept beside the summary.
9. **Usage detail.** Retry and tool-schema tokens shown apart; cost per task across turns.
10. **Named effects on tools.** Reads files, writes files, network, sends something; rules match on them.
11. **A local failure report.** Failed and stopped turns, step limits, repeated calls and tool errors of a week, with the
    reason for each. On this PC only.

## Later

12. **What Primnox knows as plain files.** Notes and projects as an Open Knowledge Format bundle the model can look through
    and Obsidian can open. Planned, not started: `.planning/specs/okf-knowledge.md`.
13. **Plans as a structure** the runtime executes, with dependencies between helpers (DAG), priorities and a budget reserved
    per task.
14. **Learned routing** from the outcome data, minding selection bias; small predictive models only after.
15. **Evidence packs** per helper instead of whole documents; semantic de-duplication of context.
16. **Video QA**: frame sampling before an MP4 is saved; per-scene rendering if video becomes its own product.
17. **Screen differencing** for desktop control.
18. **Resume an interrupted turn** where it stopped.

## Only with own model serving

KV-cache quantization and offloading, speculative decoding, continuous batching (vLLM or llama.cpp settings on the GPU).

## Outside the code

- **Tauri 2.11 → 2.13 with updater 2.14.1**, on a Windows machine. GitHub reports a critical hole in `zip` 4.6.1
  (GHSA-m665-v7pm-7grj), which only the updater uses. It can't be reached from outside: `download` checks our signature
  before the file is opened, the file stays in memory until it is installed, and the installer is an `.exe`, not a zip. The
  new version also changes `wry`, `windows` and `webview2-com`, so windows, the native browser and an update need a try by
  hand first. `glib` 0.18.5 (moderate, Linux only) comes with GTK 3 and has no newer version there. Checked 2026-12-23.
- **Installer size**: PyTorch and transformers are out since 2026-12-25; the engine packs to 372 MB on Linux, without the
  Mirror's model (370 MB). Windows not measured.
- **Primnox Web's server and database**, by hand in their dashboards (checked 2026-12-29): the health check path `/health` on Render
  (`web/README.md`); migration `0016_rights_tidied.sql`; after the next deploy migration
  `0017_no_github_backup.sql`, before it `0018_incognito_counts.sql` and `0019_health_and_controls.sql` (2026-12-31), with chat sharing `0020_shared_chats.sql`, for AI credits on several PCs `0022_credits_on_each_pc.sql` (2027-01-02, before the server that needs it), and the four `GITHUB_APP_*` settings off Render; a mail sender of its own for Supabase, whose built-in one sends a few emails
  an hour, so invitations don't arrive; and "Prevent use of leaked passwords" under Supabase's Authentication (paid plans).
- **The browser a Code session shares** (`coding/browser.py`, 2026-12-29) was tried with Chromium on Linux, on a test shop and on
  YouTube. Still to try by hand in the installed Windows app, with Edge: typing with an input method, a page opened in the pane's own
  view and handed over, and that no window or profile is left when Primnox closes. And watching a video there (`coding/watching.py`): with captions on
  YouTube, and without captions, where `primnox_backend.exe --hear` writes down what is said.
- **Primnox without its window** (`src-tauri/src/background.rs`, 2027-01-02) was compiled for Windows and its rules tested, and not run there. To try by hand
  in the installed app: × the first time and after each answer, the icon's menu, a reminder and a Code session that ends while the window is closed, opening with
  Windows, an update while only the icon is there, and that Quit leaves nothing running.
- **The model that hears videos on Cloudflare**: it comes from Hugging Face until `scripts/release/copy_models.py` and the upload
  in `docs/releasing.md` have been run once more.
- **Browser caching for Primnox Web**: the `Cache-Control` header in `web/README.md`, set on Render.
