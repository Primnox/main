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
- **Edit** your last message or **Regenerate** the reply; earlier versions stay, behind a `1 / 3` switcher.
- **Projects** carry their own instructions, and chats **file themselves** into the project they belong to (said under the reply; move one yourself and it stays put). For chats that keep returning to a topic, Primnox **suggests** a project; it never makes one on its own, and never for a sensitive topic.
- **Your instructions** (Settings › Personalization) apply to every chat.
- **Long chats don't forget**: what no longer fits is kept as a summary, sent as history and never as instructions.
- **Background tasks**: start a message with `/task` and it keeps going with a bigger budget, shows its progress, and notifies you when it needs you or is done.
- **Ctrl+Shift+Space** from anywhere opens Primnox on a new chat (new: compile-checked, not yet tried on Windows).
- **Import your chats** from a ChatGPT or Claude export.

### 🧠 Memory and knowledge
- Memory that persists across chats, searchable, with soft forgetting.
- **It remembers on its own**: what you say about yourself is saved in the background, from your own words only. Not from stories, hypotheticals, pastes or incognito; never a crisis or abuse disclosure; sensitive facts and anything about a minor only when you ask. Say "don't remember this", or "forget that" to undo.
- **Saved passwords**: "remember my wifi password is …" keeps it encrypted, apart from memory, and never shows it to any model. Ask for it and a card shows it to you. Your 12-word recovery phrase opens them on another PC.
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
GitHub, Google, Notion, Slack and the web, plus any **MCP server** (a program on your PC or a URL). Every call an MCP tool makes asks you first.

---

## Privacy and security

- **Privacy Mirror.** Before anything goes to a cloud model, names, emails, phone numbers, cards, keys and addresses are swapped for placeholders on your computer, and swapped back in the reply you see.
- **Encrypted at rest.** The database is encrypted with a key derived from a 12-word recovery phrase (AES-256-GCM). Only you hold the phrase.
- **Loopback only.** The backend listens on your own machine and nowhere else.
- **One account, one sign-in.** You sign in once (email or GitHub). After that Primnox opens straight into your chats, even offline. Backup to your own GitHub repository is optional and encrypted.

**What isn't good enough yet:** the Privacy Mirror misses a lot of PII in **romanised** Hindi and Telugu (about half on our held-out test), and it redacts greetings like "namaste" as if they were names. A red team of 560 edge cases found about 1 in 5 PII values getting through overall. Since then, phone numbers, Aadhaar, PAN, UPI, cards, keys and passwords have pattern backstops, and invisible characters no longer hide a value: on patterns alone, leaks fell from 565 to 429 of 633, and phone numbers and Indian IDs from all to none. That has **not yet been re-measured with the local model**. Names in Indian scripts, long lists of names, and names the model finds only in part still get through. See [docs/PII_REDTEAM.md](docs/PII_REDTEAM.md) and [docs/PII_ADAPTER.md](docs/PII_ADAPTER.md).

---

## Coming in 2.0.0-beta.1

Built on the branch `claude/cool-ramanujan-jbjy7z`, not merged or released yet:

- **Tasks and reminders** that actually go off, with steps, a board, and tasks on the calendar.
- **Everything links**: tasks, events, notes, reminders and chats show what they belong to. Today's items are on the home screen.
- **Voice** in any of India's 22 scheduled languages or English, recognised on your computer.
- Reaching for your mouse takes control back from Primnox. Long tasks keep going, and **Continue** picks up one that stopped.
- Save files Primnox made to Desktop, Documents or Downloads.
- A much smaller installer **without local models**. That means the Privacy Mirror in beta.1 runs on patterns alone: it replaces emails, card numbers, IP addresses, some keys and a list of large cities. It **does not scrub names**. As built, beta.1 does not scrub phone numbers (its release notes say it does) or Aadhaar, PAN and UPI IDs either; the new patterns cover them, and beta.1 gets them once it has them. Measured in [docs/PII_REDTEAM.md](docs/PII_REDTEAM.md).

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
| [PRODUCT.md](PRODUCT.md) | What Primnox is for, its four claims, and where each falls short |
| [CHANGELOG.md](CHANGELOG.md) | What changed, release by release |
| [docs/V2_README.md](docs/V2_README.md) | How the 2.0 runtime works |
| [docs/ARCHITECTURE_V2.md](docs/ARCHITECTURE_V2.md) · [docs/CONVERSATION_RUNTIME_SPEC.md](docs/CONVERSATION_RUNTIME_SPEC.md) | Architecture and the runtime spec |
| [docs/releasing.md](docs/releasing.md) | How releases and in-app updates work |
| [docs/PII_ADAPTER.md](docs/PII_ADAPTER.md) | Privacy Mirror edge cases, training and measurements |
