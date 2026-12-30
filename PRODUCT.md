# Product

<!-- impeccable:product-schema 1 -->

## Platform

Desktop, Windows first. In the browser as Primnox Web.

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
memory and the knowledge graph stay on the machine. Asked once, they can say
yes to the same chats, projects, artifacts and facts in Primnox Web; then an
encrypted copy of those is on Primnox's server, which Primnox could open unless
they set their own passphrase. Incognito chats, chats that a model on the PC
answered in, Code sessions and files never go.

## Product Purpose

A personal AI environment that runs on the user's own machine: conversations,
persistent memory, documents, sheets and slides beside the chat, Code sessions
in the user's own folders, a knowledge graph over what it has read, notes and a
calendar the model can work in, lessons that are drawn as they are explained,
and the ability to actually run code and use the desktop rather than only
describe them.

Success is a user trusting it with real work — real documents, real context,
real credentials — because the boundaries are demonstrable rather than
promised.

## Positioning

Four claims. Each is a mechanism a competitor would have to build, not a
phrase they could copy. They are the standard the product is held to. Where a
build does not meet one yet, the gap is listed under **Known gaps** below
rather than the claim being softened:

1. **Nothing leaves a chat unscrubbed.** On-device PII scrubbing (the Privacy
   Mirror) before any outbound model call, reversed on the way back so the user
   sees the real names. Code sessions are the one exception, by the owner's
   decision of 2026-12-22, and the app says so. A BIP-39 mnemonic-encrypted
   database, encrypted on disk while the app is open too (SQLCipher: AES-256
   with an HMAC-SHA512 tag per page; key from PBKDF2-SHA512 of the 12 words).
   The user holds a key the app cannot recover for them.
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

The version people have is **2.0.0-alpha.7** (2026-12-28); `main` has the work
since (see `CHANGELOG.md`). Installed copies update themselves from the signed
releases on `Primnox/public` (`docs/releasing.md`).

## Capabilities and Constraints

Confirmed capabilities on `main`:

- **Chat.** Folder- and project-organised conversations with streaming replies,
  branches, visible reasoning where the provider supports it, and a stage and timer
  while a reply waits ("Queued", "Gathering context", "Running a tool").
  Short replies by default. Incognito chats write nothing to disk and say so.
  Instructions hidden inside pasted text are named, not silently followed.
- **Memory.** Persistent and searchable, with everything it keeps on one screen
  to change and undo. It learns how the person likes their answers and what is
  going on with them lately, then settles; what has ended, ends. What is
  forgotten is erased after 30 days. A reply that claims to have saved,
  scheduled or noted something when no tool did it is challenged and corrected.
- **The workspace.** Documents, sheets, slides, designs and whiteboards beside
  the chat that the user and the model both edit, with comments, suggestions
  and versions.
- **Primnox Code.** Sessions in the user's own folders: read, edit, run, look at
  the page it built, commit. Ask, edit-only and Auto are the person's choice,
  and what can't be undone asks in all of them.
- **Documents.** A Library of uploaded files with extraction and preview, and
  a knowledge graph over them with scoped queries and a fact list.
- **Notes and canvases.** Notes the model creates and edits, each with its full
  version history. Restoring a version never loses anything.
- **Calendar and to-dos.** Primnox events the user and the model share, typed as
  one line, with reminders and repeats, alongside a Google, Outlook or Apple
  calendar added by its link. A to-do list that keeps what is on it, with times.
  "Every morning at 8, tell me the news" is done by itself.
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
  endpoint, Ollama and LlamaCpp locally, and a ChatGPT plan. Local
  models share Ollama's slots fairly between chats. A rate limit says how long
  to wait and whether it is a daily cap, and a short per-minute limit is sat
  out rather than failing the turn.
- **Integrations.** GitHub, Google, Notion, Slack and the web, all read-only.
- **Elsewhere.** A terminal client, Primnox Web in the browser (sealed before it
  leaves the page) with the same chats and memory as the PC if they want that,
  and remote control of one's own PC from there.
- **Around the app.** Usage panel (cost only as the provider reported it, never
  estimated), a status screen, a benchmark tab, Ctrl+K search and in-app
  updates.

Constraints that future work must respect:

- **Isolation is the OS's or nothing.** AppContainer on Windows, bubblewrap on
  Linux. On a platform with neither, execution is refused rather than silently
  downgraded.
- **Loopback only.** The backend binds localhost and verifies Origin on every
  state-changing request. It is not, and must not become, a network service.
- **One database.** Conversations, memory, and the graph share `primnox.db`,
  so there is exactly one file to encrypt, copy, or lose.
- **Honest failure over silent fallback.** A turn that produced nothing fails
  with a reason; isolation that cannot be established refuses to run.

Known gaps, stated rather than hidden:

- **Claim 1, what still gets through.** On the red team (560 held-out edge
  cases, `docs/PII_REDTEAM.md`) 18 of 633 personal details reach a hosted model;
  it was 130 until 2026-12-23. What is left: names inside romanised sentences,
  names with an ending stuck on, and less common names in Indian scripts.
- **Claim 1, romanised text.** Greetings like `namaste` are taken for names, and
  more names get through than in English. A LoRA adapter cuts romanised name
  leaks from 46% to 5% (Hindi) and from 40% to 8% (Telugu) on its own held-out
  data, but leaked slightly more than the base model on the red team, so it is
  not shipped (`docs/PII_ADAPTER.md`).
- **Claim 1 on the web.** Primnox Web has no Privacy Mirror: what is typed there
  goes to the model as it is, and the documentation says so.
- **Claim 4, sign-in.** The app needs one sign-in, online, before first use.
  After that it runs offline, but "no cloud account" is not true of a fresh
  install.
- Registry reads inside the Windows sandbox cannot be blocked by AppContainer
  alone. The sandbox disk limit is best-effort for sub-poll bursts. A locked
  vault cannot currently be recovered from the UI if the OS keychain entry is
  lost.

## Brand Commitments

Name: Primnox. Existing icon set and installer identity ship with the Tauri
bundle.

Voice, as established by the product's own copy: plain, specific, and
non-euphemistic — failure states say what happened and what was lost, and
permission prompts say what will actually run. Marketing register is avoided
inside the product.

## Evidence on Hand

- Normative specs: `docs/CONVERSATION_RUNTIME_SPEC.md`, `docs/ARCHITECTURE_V2.md`.
- Verification suite: `backend/tests/`, layered L0 contracts through L4 chaos,
  plus perf budgets; `frontend/tests/`, `packages/ui/tests/` and `qa/web/` (whole
  pages in real browsers) for the interface.
- End-to-end harness: `scripts/harness` drives the real app across memory,
  computer use, notes and calendar, the sandbox and Study, graded from ground
  truth (window state, notes read back, files the sandbox made, exact numbers).
- Measured sandbox boundary results (filesystem, network, credentials,
  clipboard, process handles, named pipes, resource limits, cross-execution
  isolation) in `backend/tests/test_sandbox_isolation.py`. The Linux backend's
  measurements are in `backend/primnox2/sandbox/bubblewrap.py`.
- Privacy Mirror measurements: `backend/bench_scrubber.py`, and the held-out
  evaluation in `docs/PII_ADAPTER.md`.
- What it costs and how it holds up beside Claude Code on the same model:
  `docs/engineering-audit.md`.
- Signed installers and the update channel: `docs/releasing.md`.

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
