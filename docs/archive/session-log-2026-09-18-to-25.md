# Session log: 18–25 September 2026

One long working session, from a real-world test of Primnox's computer control to shipping ten branches' worth of work to `main` and tidying the repository. Times are IST. `main` ended at `dd08614` on `github.com/Primnox/main`.

## The short version

- **Computer control was tested on the real desktop.** As shipped, it passed 1 of 17 goal-only tasks. The causes are specific bugs, listed below. Fixing them was deferred at your request.
- **A shipping order was agreed:** sign-in first, then a smaller installer, then an updater, then code signing.
- **Desktop sign-in and encrypted backup were built.** They use the Primnox Web account, and three bug hunts (38, 36 and 18 bugs) hardened them and the chat.
- **Local models now get the full context window.** Ollama had been loading them with 4,096 tokens. A Claude prompt-cache leak that raised token cost was also fixed.
- **The test suite stopped reporting false failures:** 13 graph tests that failed only in worktrees, and an upload test that flaked.
- **A deck builder was specced and prototyped.** The OKF knowledge format was specced. Neither is built yet.
- **Four Claude tester agents found 43 front-end bugs,** working only through the UI. All 43 are fixed.
- **Agent Reach was built in.** Links from Stack Overflow, Reddit, X, YouTube, GitHub, RSS feeds and forums are read properly, on this computer.
- **Everything finished was merged, tested and pushed to `main`.** Merged branches and worktrees were then removed.

---

## 1. Real-world computer-use evaluation (18 Sep)

Primnox's own agent loop drove the real Windows desktop through the cua driver, with `gemma4:26b` as the model. It had to use real Explorer, Notepad, Settings and files, and got goals only. Each verdict was read off the machine (files, registry, processes), never taken from what the agent claimed.

**Results:**
- **As shipped:** 1 of 17 tasks passed. 14 of 17 reached for the sandboxed shell, and only 5 ever used the desktop tools.
- **A simpler capability matrix,** calling each tool directly on each app with no model involved: 12 of 16 cells worked on the cua backend.

**Defects found:**
1. **`click_element` and `type_into` crash on the cua backend.** They pass the native snapshot, which is always `None` on that route, into `selector_for` (`tools/computer.py`). These are the only two tools that change anything on screen.
2. **The driver's output is decoded as cp1252.** It is UTF-8 (`computer/cua_driver.py`). An emoji in any window title, such as Discord's, kills the read.
3. **A phrasing regex hides the desktop tools.** `cognition/tool_domain.py` has no match for Explorer, folder, file or rename tasks, so the desktop tools are never offered for them.
4. **The window description is cut before the content.** A real Explorer window has 159 elements, and the model is shown 28: all navigation pane and toolbar, none of the files.
5. **Nothing can start a program.** `launch_app`, `list_apps`, `invoke_menu` and the clipboard tools exist in the driver but are not exposed.

**What was fixed:** key names a model uses ("multiply", "equals"), typing runs of digits in one call, and an honest refusal for XAML apps like Calculator. These were committed later, during the release, as `3e125c5`.

**Status:** defects 1–5 are still in `main` (checked 25 Sep). You deferred computer-use fixes ("we can push afterwards").

## 2. What's left before shipping (19–21 Sep)

- **Missing:** accounts and sign-in, an updater, code signing, and macOS/Linux builds (declared in the config, never built).
- **Updater without a domain:** GitHub's permanent release URL `github.com/Primnox/public/releases/latest/download/latest.json`, with a minisign key you generate yourself.
- **Licence and visibility:**
  - Primnox is BSL 1.1: source-available, not open source.
  - `Primnox/main` is public.
  - `Primnox/public` holds only binaries and a README, and must stay public so anonymous updates work.
- **The installer is 712 MB.** PyTorch (498 MB) is bundled only for the Privacy Mirror model. Moving that model to onnxruntime is the fix.
- **Agreed order:** sign-in → shrink the installer → updater → code signing.

## 3. Desktop sign-in and backup (21–23 Sep)

Branch `feature/desktop-github-signin`, now in `main`.

**21 Sep:**
- GitHub sign-in, plus encrypted backup to your own private repo.
- The code review passed on round 2. 101 backend and 34 frontend tests.
- The hard-coded name in the sidebar and the greeting was replaced with the signed-in account's name.

**22 Sep:**
- Reworked so the account is **Primnox Web's account** (email and password, or Continue with GitHub). "Connect GitHub" is now used only for backup.
- An adversarial hunt found **38 bugs**, all fixed (`16c1e56`). Examples:
  - Windows' 1,280-character keyring limit silently lost the session on every restart.
  - A crash could leave a plaintext copy of the database behind.
  - DNS rebinding: the `Host` header is now pinned.
  - Encryption switched on before you had confirmed the recovery words.
  - Screen readers heard no error anywhere in the app, because the live-region announcer was missing.
- Tests afterwards: 202 backend, 59 frontend.

**23 Sep:**
- **Beta check-in:** one row per computer in the existing `devices` table, so daily offline use still counts as activity.
- **Opt-in escrow** of the recovery words and the GitHub token (`1df29c6`). I advised against escrowing both together, since together they give full access to a tester's backup. You chose to include both. It is opt-in per person and cleared on sign-out.
- A second hunt found **36 more bugs**, all fixed (`32780fb`). Examples:
  - Turning escrow off while offline, or signing out, left the keys uploaded.
  - The text `"false"` turned escrow on.
  - The escrowed GitHub token went stale after GitHub renewed it.
  - A second person on the same computer never checked in.

## 4. Chat interface hunt (23 Sep)

**18 bugs** fixed (`fb1e379`), and hard-coded personal values removed (`1d811c3`):
- **Answering the model's question sent a new message.** The waiting reply sat stuck for 10 minutes.
- **The transcript never scrolled.** A long chat opened at its oldest message.
- **Remote images in replies loaded by themselves.** That is a prompt-injection data leak. They now load only on a click.
- **Other fixes:**
  - sending with a deleted attachment got stuck on "Thinking…";
  - Stop cancelled the wrong message when a follow-up was queued.

## 5. OKF knowledge spec (23 Sep)

`.planning/specs/okf-knowledge.md` passed Gate 1 and is a draft; nothing is built. The design is a hybrid:
- **Becomes OKF:** notes and projects become Open Knowledge Format bundles, which the model browses with `okf_list` and `okf_read`, so a note from last week's chat can be found today.
- **Stays as it is:** attached-document search (and its 161-case regression suite), memory, and the code graph.

## 6. Token cost and local context (23 Sep)

Branch `fix/ollama-context`: `9c3b19a`, `740004b`, `c029fbc`.

- **Ollama's `/v1` route ignores the context size** and loads models at 4,096 tokens, while Primnox's system prompt is larger than that. Primnox now uses Ollama's native `/api/chat` with a `models.ollama_context` setting (default 32,768). Prompt length follows that setting.
- **The same long prompt, before and after:**
  - tokens the model actually read went from 2,050 to 5,844 (all of it);
  - the 9B model fits in 6.6 GB, fully on the RX 9060 XT;
  - later turns reuse the unchanged start of the prompt (0.10 s, against 1.12 s before).
- **Claude cost:** the cache marker covered the whole system prompt, including the part looked up for each question. So each turn paid 1.25× to write a new cache entry that was never read back. Only the fixed preamble is marked now.
- The default local model became `huihui_ai/qwen3.5-abliterated:9b`, at your request.

## 7. Test-suite isolation (23 Sep)

Branch `fix/graph-dot-path` (`0959675`). Result: 1,557 passed, 0 failed, on two runs.

- **The graph importer skipped any folder with a "noise" folder above it,** such as `.worktrees`, `build`, `dist` or `target`. This was a real product bug, not only a test problem.
- **Tests fell back to real models** (the installed Ollama and OmniRoute) when a fake model failed. They now point at an address that fails instantly.
- **An upload test waited on job workers** that an earlier test had stopped. Each test now starts with running workers.

## 8. Deck builder (23 Sep)

**Spec:** `.planning/specs/deck-builder.md` (Gate 1 passed). The model writes PowerPoint and PDF decks while an agent cursor visibly builds each slide. The spec also includes a notice for when the local model is busy, offering Wait or Send to a cloud model; it never switches by itself.

**Prototype:** `feature/deck-builder` (`01d4cb0`), local only. After you called the first slides "basic", they were redesigned with a clearer visual hierarchy and a paper theme.

**Findings:**
- This machine reports reduced motion, so a "Build animation" setting is needed or the cursor never shows.
- Of the 43 suggested design datasets, about 36 are real and 6 look invented. MoGUI and MoCon are excluded for non-commercial licences.
- UICrit, Screen Annotation, Enrico and RICO semantic annotations were downloaded with your approval, to `Documents\Primnox-design-refs`.

**Not done:** the design review (Design Gate) was interrupted and has not run.

## 9. Front-end bug hunt (23–24 Sep)

Four Claude testers used the app only through its UI. Each had its own scratch backend and local model. Full report: `.planning/qa/fe-bughunt-2026-09-23/SUMMARY.md`.

| Tester | Local model | Focus | Raw findings |
|---|---|---|---|
| Opus 5.5 | qwen3.5 9B | End-to-end tasks | 23 |
| Opus 5.5 | qwen3.5 0.8B | Edge cases, accessibility, layout | 24 |
| Sonnet 5 | qwen3.5 9B | Chat core | 10 |
| Haiku 4.5 | gemma4 26B | Everything outside chat | 5 |

**62 raw findings became 43 real bugs:**
- 8 were duplicates;
- 3 were missing features;
- 3 were unconfirmed;
- 5 were rejected.

**By severity:**
- **2 critical:** Settings said shell commands would ask first, but they ran without asking; changing the setting did nothing until a restart.
- **5 high:** incognito chats were kept; drafts followed you into other chats; prices became maths formulas; a hard-coded name; at 375 px the chat was 79 px wide.
- **19 medium.**
- **17 low.**

**Why five were rejected:** the testers shared one browser pane, so one tester's clicks landed in another's tab and produced convincing fake bugs.

## 10. Fixing all 43 (24–25 Sep)

Branch `fix/fe-bughunt`: `5372514` (backend), `08787d0` (frontend), `5fb5374` (test). 15 new backend and 18 new frontend tests.

- **Permissions:** the approval mode is read on every request, and Settings shows the mode in force.
- **Reloads keep everything:** tool steps, reasoning, grants and notices are stored with each reply.
- **Tool loops end with an answer:**
  - at the step limit, the model gets one last call to answer from what it found;
  - identical calls that failed, or that change something, are not repeated.
- **Incognito:** leaving an incognito chat ends it, memory tools are never offered in one, and its draft never leaks into another chat.
- **Replies:** a `$` before a digit stays money, and single line breaks stay line breaks.
- **Layout:** below 900 px the sidebar stays as icons, and below 1100 px the context panel floats over the chat.
- **Search** covers message and document text and works from the keyboard.

## 11. Agent Reach (24–25 Sep)

Inspired by [Agent-Reach](https://github.com/Panniantong/Agent-Reach) (MIT). Branch `feature/agent-reach`: `10b6475`, `0ea47e7`, `9600fbb`. 36 new tests.

**Your decisions:**
- built-in tools, not a separate command-line tool;
- pages read only on this computer, never through a cloud reader;
- every source type.

| Source | How it's read |
|---|---|
| Stack Overflow / Stack Exchange | Public API, accepted answer first |
| Reddit | Anonymous RSS view; with your cookie (optional, kept in the keyring), scores and threaded replies |
| X | Public embed endpoint, single posts, no sign-in |
| YouTube | Title plus timestamped captions |
| GitHub | Existing readers |
| RSS / Atom | Detected by content type or by sniffing the content |
| Forums (XDA and others) | Every post kept, not only the first |

**Out of scope:** X timelines and search. They need X's private API, which X's terms forbid automating.

**Testing with the real local model showed it answered none of the links at first.** Three causes, all fixed:
1. Tool results were compacted before the model saw them.
2. Results were framed as if the content were stored elsewhere.
3. Long pages were cut mid-sentence.

With the Ollama context fix, all source types answered correctly.

## 12. Release to `main` (25 Sep)

**Merged** on a separate release branch, so your working checkout stayed untouched until the end:
- `feature/primnox-new-ui`, `fix/ollama-context`, `fix/graph-dot-path`, `fix/chat-bughunt`, `fix/fe-bughunt`, `feature/integrations`, `feature/agent-reach`, `feature/desktop-github-signin`, `fix/cua-gaps`.
- The uncommitted computer-use work from 18 Sep (`3e125c5`).
- Another session's per-turn model choice, reviewed and committed (`f5d7d72`). It lets one message use a different model without changing the setting.
- A crash the merge exposed: a partial account reply broke the app behind the sign-in screen (`dd08614`).

**Conflicts** were resolved by keeping both sides where branches added different things at the same spot (tool fields, Settings tabs). The step limit went from 8 to 16, since the computer-use benchmark had measured that 8 stops most real-app tasks midway.

**Checks before the push:**
- Backend: 2,047 passed, 0 failed.
- Frontend: 111 tests, typecheck and production build all pass.
- Secret scan: the only match was Supabase's public anon key, which is meant to ship in apps.
- Push: a clean fast-forward of 53 commits, `69413c6..dd08614`.

**After the push,** GitHub reported **33 Dependabot alerts** (2 critical). They come from existing dependencies; `fix/dependabot-dev-tooling` addresses some of them.

## 13. Repository tidy-up (25 Sep)

**Removed:**
- 30 worktrees;
- 5 orphan folders;
- 36 merged local branches;
- 11 merged GitHub branches.

**Kept on purpose:**
- `fix/dependabot-dev-tooling` and `feature/deck-builder` (with their worktrees).
- On GitHub, three branches with work not in `main`:
  - `claude/code-cleanup-after-pull-wlsr9n`: a CI fix and an Outlook time-zone fix;
  - `claude/implement-as-instructed-qsxrmn`: the V2 substrate and a sandbox fix;
  - `shelved/video-editor`.
- Stash `stash@{0}` ("routing-override-2026-09-14"). Every line of it is already in `main`, so it can be dropped.

## Still open

- [ ] **Delete seven leftover local branches.** Their folders are gone, but the safety check blocked deleting the branches themselves:
  ```bash
  git branch -D feature/app-shell-titlebar-nav-rail test/fe-eval feature/fluent-look feature/new-ui-file-icons feature/new-ui-integration-logos feature/new-ui-search-settings feature/new-ui-settings-polish
  ```
- [ ] **Sign-in, before testers:**
  - add `http://127.0.0.1:4109/**` to the Supabase project's Redirect URLs;
  - apply migration `0003_beta_key_escrow.sql`;
  - for Connect GitHub, turn on Device Flow and make the `primnox-data` GitHub App public.
- [ ] **Shipping order:** shrink the 712 MB installer, add the updater, add code signing.
- [ ] **Merge `fix/dependabot-dev-tooling`** and work down the 33 alerts.
- [ ] **Computer-use defects 1–5** from section 1.
- [ ] **Backup gaps:**
  - backup covers `primnox.db` only (not attachments or workspaces);
  - restore is not built.
- [ ] **Deck builder:** run the Design Gate, then the plan.
- [ ] **OKF:** confirm the spec's open decision, then plan it.
- [ ] **Decide on the three GitHub branches** with unmerged work.

## Lessons

- **Give each browser-testing agent its own tab.** Shared tabs produce convincing fake bugs.
- **Test with the real model, not only unit tests.** Agent Reach passed its unit tests and still failed every real question until a turn trace showed why.
- **Check the context size Ollama actually loaded.** 4,096 tokens explains many "the model ignored its instructions" failures.
- **Merge on a release branch.** It kept the working checkout, and another session's uncommitted work, untouched until everything was green.
