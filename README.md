# Primnox

> A personal AI environment for your desktop. It remembers, reads your documents, runs code in a real sandbox, and uses your computer, while your data stays on your machine.

**Version on `main`:** `2.0.0-alpha.1` + unreleased work · **Windows** (chat also runs on Linux and macOS from source) · [Releases](https://github.com/Primnox/public/releases)

Installed copies update themselves from signed releases. See [docs/releasing.md](docs/releasing.md).

---

## What it does

### 💬 Chat
- Conversations in folders and projects, streaming replies, visible reasoning where the model shows it.
- A waiting reply says what it is doing and for how long ("Queued", "Gathering context", "Running a tool").
- **Incognito** chats write nothing to disk, and the chat says when it is incognito.
- If pasted text contains instructions, Primnox points them out instead of quietly following them.

### 🧠 Memory and knowledge
- Memory that persists across chats, searchable, with soft forgetting.
- If a reply claims "saved", "added to your calendar" or "noted" when nothing was actually saved, it is caught and corrected.
- A **Library** of your uploaded files with extraction and preview, and a **knowledge graph** over them.

### 📝 Notes, canvases and calendar
- Notes the model can create and edit, each with its full version history.
- A calendar you and the model share, alongside Google Calendar when connected.

### 🎓 Study
- Ask about a topic and get a lesson that is **drawn as it is explained**: sorting, stacks and queues, BFS and DFS, binary search trees and more.
- Code computes every drawn step, so the picture always matches what the algorithm really does. Lessons are written in your language.

### 🧪 Code in a real sandbox
- Python, Node and shell, with pandas and matplotlib.
- Isolated by the operating system: a Windows AppContainer, or bubblewrap on Linux. Where neither exists, code is refused, never run unprotected.

### 🖥️ Your files and your desktop
- Primnox can list, change and open files in your folders. Every change is shown to you in full and approved before it runs.
- **Desktop control** (experimental): Primnox can operate apps for you. The screen edge glows while it does, and holding **Esc** takes control back.

### ⚙️ Models
- Any OpenAI-compatible or Anthropic endpoint, the OmniRoute gateway, and **local models** through Ollama or LlamaCpp.
- Several chats share a local model fairly ("Waiting for the local model · 2 replies ahead").
- Rate limits are explained: how long to wait, and whether it is a daily cap.
- A usage panel shows replies, tokens and cost, with cost only ever as the provider reported it.

### 🔌 Integrations
GitHub, Google, Notion, Slack and the web.

---

## Privacy and security

- **Privacy Mirror.** Before anything goes to a cloud model, names, emails, phone numbers, cards, keys and addresses are swapped for placeholders on your computer, and swapped back in the reply you see. Code sessions don't use it: there a cloud model gets your files as they are.
- **Encrypted at rest.** The database is encrypted with a key derived from a 12-word recovery phrase (AES-256-GCM). Only you hold the phrase.
- **Loopback only.** The backend listens on your own machine and nowhere else.
- **One account, one sign-in.** You sign in once (email or GitHub). After that Primnox opens straight into your chats, even offline. Backup to your own GitHub repository is optional and encrypted.

**What isn't good enough yet:** the Privacy Mirror misses a lot of PII in **romanised** Hindi and Telugu (about half on our held-out test), and it redacts greetings like "namaste" as if they were names. A red team of 560 edge cases finds about 1 in 5 PII values getting through overall: phone numbers, Indian IDs, names in Indian scripts, names split by invisible characters, long lists of names. About half of those the model found only in part, or found and the mirror then threw away. See [docs/PII_REDTEAM.md](docs/PII_REDTEAM.md) and [docs/PII_ADAPTER.md](docs/PII_ADAPTER.md).

---

## Coming in 2.0.0-beta.1

Built on the branch `claude/cool-ramanujan-jbjy7z`, not merged or released yet:

- **Tasks and reminders** that actually go off, with steps, a board, and tasks on the calendar.
- **Everything links**: tasks, events, notes, reminders and chats show what they belong to. Today's items are on the home screen.
- **Voice** in any of India's 22 scheduled languages or English, recognised on your computer.
- Reaching for your mouse takes control back from Primnox. Long tasks keep going, and **Continue** picks up one that stopped.
- Save files Primnox made to Desktop, Documents or Downloads.
- A much smaller installer **without local models**. That means the Privacy Mirror in beta.1 runs on patterns alone: it replaces emails, card numbers, IP addresses, some keys and a list of large cities. It **does not scrub names or phone numbers** (beta.1's release notes say it does phones; it has no pattern for them), nor Aadhaar, PAN or UPI IDs. Measured in [docs/PII_REDTEAM.md](docs/PII_REDTEAM.md).

---

## Run it from source

```bash
cd backend && python run.py
```

```bash
cd frontend && npm install && npm run dev
```

With no network and no key, to tell a runtime bug from a provider problem:

```bash
cd backend && python run_echo.py
```

Tests: `cd backend && python -m pytest tests/ -q`. End-to-end harness: `python -m scripts.harness` (see `scripts/harness/README.md`).

---

## Docs

| | |
|---|---|
| [documentation/](documentation/) | **The documentation**: how to use Primnox, all of Code, a full reference, how it works inside. `node documentation/build.mjs` makes the site in `documentation/site` |
| [PRODUCT.md](PRODUCT.md) | What Primnox is for, its four claims, and where each falls short |
| [DESIGN.md](DESIGN.md) | The interface: Fluent v9 theme, the brand ramp, the fluid motion language, and what is decided but not built |
| [docs/ANIMATIONS.md](docs/ANIMATIONS.md) | Every animation and loader in the app: what it shows, where it is used, timing, reduced motion |
| [CHANGELOG.md](CHANGELOG.md) | What changed, release by release |
| [docs/V2_README.md](docs/V2_README.md) | How the 2.0 runtime works |
| [docs/ARCHITECTURE_V2.md](docs/ARCHITECTURE_V2.md) · [docs/CONVERSATION_RUNTIME_SPEC.md](docs/CONVERSATION_RUNTIME_SPEC.md) | Architecture and the runtime spec |
| [docs/releasing.md](docs/releasing.md) | How releases and in-app updates work |
| [docs/PII_ADAPTER.md](docs/PII_ADAPTER.md) | Privacy Mirror edge cases, training and measurements |
