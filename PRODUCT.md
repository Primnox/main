# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

General desktop users who want an AI assistant on their own machine. Not
assumed to be developers: the technical capabilities (sandboxed execution,
knowledge graph, local model routing) must stay usable without the user
understanding how any of them work. A privacy-conscious or technical user is
a subset to serve, never the floor to design for. Many users type in Hindi,
Tamil, Telugu and other Indian languages, often romanised and mixed with
English, and the product must work for them as well as for English.

Single-user, single-machine. There is one Primnox account (email and password,
or GitHub), shared with Primnox Web. A person signs in once, and after that
the app opens straight into their chats, offline included. Conversations,
memory and the knowledge graph stay on the machine. The only copy anywhere
else is the optional encrypted backup to the user's own GitHub repository.

## Product Purpose

A personal AI environment that runs on the user's own machine: conversations,
persistent memory, document ingestion, a knowledge graph over what it has
read, notes and a calendar the model can work in, Study lessons that are drawn
as they are explained, and the ability to actually run code and use the
desktop rather than only describe them.

Success is a user trusting it with real work — real documents, real context,
real credentials — because the boundaries are demonstrable rather than
promised.

## Positioning

Four claims. Each is a mechanism a competitor would have to build, not a
phrase they could copy. They are the standard the product is held to. Where a
build does not meet one yet, the gap is listed under **Known gaps** below
rather than the claim being softened:

1. **Nothing leaves unscrubbed.** On-device PII scrubbing (the Privacy Mirror)
   before any outbound model call, reversed on the way back so the user sees
   the real names. A BIP-39 mnemonic-encrypted database at rest (AES-256-GCM,
   PBKDF2-SHA512). The user holds a key the app cannot recover for them.
2. **Verified runtime, not vibes.** A normative written spec (CRS/1.0) with a
   layered verification suite proving the runtime behaves — including failure
   states, cancellation, crash recovery, and reconnect replay — plus an
   end-to-end harness that drives the real app and grades it from ground
   truth.
3. **Real OS-level sandboxed execution.** Model-generated code runs inside a
   Windows AppContainer, or bubblewrap on Linux, with filesystem, network,
   process, memory, CPU, and cross-execution isolation enforced by the OS.
4. **Runs fully local, any provider.** Works against a local model (Ollama,
   LlamaCpp) with no network at all. Cloud providers are optional and
   swappable, never required.

These are testable claims and are expected to stay tested. A change that
weakens one without measurement is a regression regardless of what it adds.

## Operating Context

Desktop app, Windows first. A Tauri shell hosts the UI and supervises a
bundled backend on `127.0.0.1:4109`. All state lives in a single SQLite
database (`primnox.db`) under the user's profile. Chat also runs on Linux and
macOS from source; the sandbox runs on Windows and Linux.

The user works in long-running conversations, attaches their own documents,
and lets work accumulate: memory persists across chats, and ingested material
joins a knowledge graph the runtime consults on its own rather than waiting
to be asked.

Version on `main`: **2.0.0-alpha.1** plus unreleased work (see
`CHANGELOG.md`). Installed copies update themselves from the signed releases
on `Primnox/public` (`docs/releasing.md`). V2 is the product going forward;
V1's source is retained in-repo but no longer built or shipped.

## Capabilities and Constraints

Confirmed capabilities on `main`:

- **Chat.** Folder- and project-organised conversations with streaming replies,
  visible reasoning where the provider supports it, and a stage and timer
  while a reply waits ("Queued", "Gathering context", "Running a tool").
  Short replies by default. Incognito chats write nothing to disk and say so.
  Instructions hidden inside pasted text are named, not silently followed.
- **Memory.** Persistent, searchable, with soft forgetting. A reply that
  claims to have saved, scheduled or noted something when no tool did it is
  challenged and corrected. It also saves on its own: after each reply the
  user's own message is read once and facts about them are filed through
  the usual rules (a preference as a fact, never an order). Not from
  stories, hypotheticals, pastes, incognito, or messages typed for someone
  else; never a secret, a crisis or abuse disclosure; sensitive facts and
  anything about someone under 18 only when asked. "Forget that" undoes.
- **Saved passwords.** An explicit "remember my wifi password is …" is kept
  encrypted (AES-256-GCM) apart from memory, never shown to a model, shown
  to the user in a card, and opened on another PC by the 12-word phrase.
- **Chat.** Edit the last message or regenerate the reply, with earlier
  versions kept. The user's own instructions, and each project's, apply to
  every chat (and pass the Privacy Mirror). Chats file themselves into the
  project they belong to; new projects are only ever suggested. Long chats
  keep what no longer fits as a summary, sent as history. `/task` runs a
  long job in the background with a bigger budget and notifications.
  Ctrl+Shift+Space opens a new chat from anywhere. ChatGPT and Claude
  exports import into projects of their own.
- **Documents.** A Library of uploaded files with extraction and preview, and
  a knowledge graph over them with scoped queries and a fact list.
- **Notes and canvases.** Notes the model creates and edits, each with its full
  version history. Restoring a version never loses anything.
- **Calendar.** Primnox events the user and the model share, alongside Google
  Calendar when it is connected.
- **Study.** A topic becomes a lesson that is drawn as it is told: sorting,
  stacks and queues, BFS and DFS, binary search trees and more. The model
  decides what to show; code computes every drawn state, so a drawing cannot
  disagree with what the algorithm does. It writes in the learner's language.
- **Sandboxed execution.** Python, Node and shell, with pandas and matplotlib,
  in persistent and ephemeral workspaces.
- **Your files and desktop.** File tools that list, change and open things in
  the user's known folders, each change shown in full and approved before it
  runs. Desktop control (still experimental) drives apps through accessibility
  trees: the screen edge glows while it does, and holding Esc stops it.
- **Models.** Per-provider model profiles. Any OpenAI-compatible or Anthropic
  endpoint, Ollama and LlamaCpp locally, and the OmniRoute gateway. Local
  models share Ollama's slots fairly between chats. A rate limit says how long
  to wait and whether it is a daily cap, and a short per-minute limit is sat
  out rather than failing the turn.
- **Integrations.** GitHub, Google, Notion, Slack and the web, and any MCP
  server the user adds (stdio or streamable HTTP); every MCP tool call asks
  first, and a server gets none of Primnox's own keys.
- **Around the app.** Usage panel (cost only as the provider reported it, never
  estimated), Mission control, a benchmark tab, Ctrl+K search, in-app updates,
  and the optional encrypted backup to the user's own GitHub repository.

Constraints that future work must respect:

- **Isolation is the OS's or nothing.** AppContainer on Windows, bubblewrap on
  Linux. On a platform with neither, execution is refused rather than silently
  downgraded.
- **Loopback only.** The backend binds localhost and verifies Origin on every
  state-changing request. It is not, and must not become, a network service.
- **One database.** Conversations, memory, and the graph share `primnox.db`,
  so there is exactly one file to encrypt, back up, or lose.
- **Honest failure over silent fallback.** A turn that produced nothing fails
  with a reason; isolation that cannot be established refuses to run.

Known gaps, stated rather than hidden:

- **Claim 1, romanised text.** Measured through the Privacy Mirror on held-out
  data, about half of the PII in romanised Hindi (49%) and Telugu (44%) still
  reaches the cloud model, and greetings like `namaste` are redacted as names
  (70–84%). A LoRA adapter cuts romanised name leaks on that data from 46% to
  5% (Hindi) and from 40% to 8% (Telugu), but on the red team it leaks slightly
  more than the base model (140 against 130 of 633), so it is not shipped
  (`docs/PII_ADAPTER.md`).
- **Claim 1, the red team.** 560 held-out edge cases (`docs/PII_REDTEAM.md`):
  130 of 633 PII values reach the provider through `main`'s mirror as last
  measured with the model. Phone numbers, Aadhaar, PAN, UPI, cards, keys and
  passwords now have pattern backstops and invisible characters are
  normalised away (patterns alone: 565 to 429 leaked), but the model column
  has not been re-measured since. 12 of 18 native-script names leak. About half of the leaks are values the model
  found only in part, or found and the mirror then discarded (its
  word-fragment check, and overlapping labels resolved before gating).
- **Claim 4, sign-in.** The app needs one sign-in, online, before first use.
  After that it runs offline, but "no cloud account" is not true of a fresh
  install.
- **2.0.0-beta.1 (unmerged, see below).** It ships no local models, so the
  Privacy Mirror runs on patterns only and **names are not scrubbed**, and chat
  and memory use a cloud model. Against claims 1 and 4 that is a step back. It
  must say so wherever the claims appear, and Settings › Privacy already reads
  "Patterns only". **Phone numbers are not scrubbed either**: beta.1's release
  notes say they are, but no pattern for them exists, and 37 of 40 phone
  numbers in the red team went out as typed (`docs/PII_REDTEAM.md`). The
  release notes are wrong and need correcting before it ships, or beta.1
  needs the new phone and ID patterns, which close that measured gap.
- **The automatic features are measured only in part.** Memory capture,
  auto-filing, auto-compact and background tasks each have a red-team set
  (`scripts/redteam_auto/`, 658 cases), but only their deterministic guards
  are scored (memory capture: 97 of 237 harmful proposals stopped by code
  alone, 81 of 97 good ones kept, the rest by policy). What a real model
  proposes for each is not measured yet. Quick ask is compile-checked, not
  run on Windows.
- Registry reads inside the Windows sandbox cannot be blocked by AppContainer
  alone. The sandbox disk limit is best-effort for sub-poll bursts. A locked
  vault cannot currently be recovered from the UI if the OS keychain entry is
  lost.

## Coming in 2.0.0-beta.1

On the branch `claude/cool-ramanujan-jbjy7z`, built but not merged into
`main` and not yet released (`docs/release-notes/v2.0.0-beta.1.md` there):

- Tasks and reminders that go off, with steps, a board, and tasks on the
  calendar. A calendar event can remind you, and the reminder moves with it.
- Everything links: tasks, events, notes, reminders and chats show what they
  belong to, Today sits on the home screen, and Ctrl+K finds tasks and events.
- Voice in any of India's 22 scheduled languages or English, recognised on the
  computer. Replies are in English.
- Reaching for the mouse takes control back from Primnox. Long tasks keep going
  while they make progress, and Continue picks up one that stopped.
- Save a file Primnox made to Desktop, Documents or Downloads. Optionally,
  record the screen while Primnox works.
- Documents that disagree are marked in the knowledge graph. A full name goes
  to the cloud as one placeholder.
- A much smaller installer, without local models (see Known gaps).

## Brand Commitments

Name: Primnox. Existing icon set and installer identity ship with the Tauri
bundle.

Voice, as established by the product's own copy: plain, specific, and
non-euphemistic — failure states say what happened and what was lost, and
permission prompts say what will actually run. Marketing register is avoided
inside the product.

## Evidence on Hand

- Normative specs: `docs/CONVERSATION_RUNTIME_SPEC.md`, `docs/ARCHITECTURE_V2.md`.
- Verification suite: `backend/tests/` (179 test files), layered L0 contracts
  through L4 chaos, plus perf budgets.
- End-to-end harness: `scripts/harness` drives the real app across memory,
  computer use, notes and calendar, the sandbox and Study, graded from ground
  truth (window state, notes read back, files the sandbox made, exact numbers).
- Measured sandbox boundary results (filesystem, network, credentials,
  clipboard, process handles, named pipes, resource limits, cross-execution
  isolation) in `backend/tests/test_sandbox_isolation.py`. The Linux backend's
  measurements are in `backend/primnox2/sandbox/bubblewrap.py`.
- Privacy Mirror measurements: `backend/bench_scrubber.py`, and the held-out
  evaluation in `docs/PII_ADAPTER.md`.
- Real shipping installer pipeline and the signed update channel, built and
  published by hand as `docs/releasing.md` describes (the repository runs no
  GitHub Actions).

No customer testimonials, usage numbers, benchmarks, press, or pricing exist.
Future work must not fabricate any of these.

## Product Principles

1. **A boundary that isn't measured isn't a boundary.** Every privacy or
   isolation claim is backed by a test that would fail if it stopped being
   true.
2. **Local is the default, not the fallback.** The product must remain fully
   usable with no cloud provider and no network.
3. **Say what actually happened.** Errors, permissions, and limits are
   reported specifically, including when the answer is unflattering.
4. **Technical depth, non-technical surface.** Power features must not require
   understanding their implementation to use safely.
5. **The user's data outlives the session.** Memory, documents, and the graph
   accumulate and remain the user's to inspect, export, or delete.

## Accessibility & Inclusion

**WCAG 2.1 AA** is the target standard. Contrast ratios, keyboard reachability
for every interactive control, visible focus, and accessible names are held to
AA, and a regression against it is treated as a defect rather than a polish
item.
