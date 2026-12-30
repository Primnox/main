# Primnox

> An AI app for your own computer. It chats, remembers, makes documents, writes code in your folders and works your apps, and your data stays with you.

**Version:** 2.0.0-alpha.7, with newer work on `main` ([what changed](CHANGELOG.md)) · **Windows** (most of it runs from source on Linux and macOS too) · [Download](https://github.com/Primnox/public/releases)

Everything you say to Primnox and everything it remembers is in one database on your machine. The model can run on your own computer, with nothing sent anywhere, or be a hosted one, with names and other personal details swapped out first.

---

## What it does

- **Chat.** Folders and projects, branches, attached files and pictures. While a reply waits it says what it is doing and for how long. An **incognito** chat writes nothing down.
- **Remember.** Facts about you that last across chats, how you like your answers, and what is going on with you lately. You see all of it, change it and undo it. What you ask it to forget is erased after 30 days, and some things are never kept: card and ID numbers, passwords, and more.
- **Work beside the chat.** Documents, sheets, slides, designs and whiteboards that you and Primnox both edit, with comments, suggestions and every version kept.
- **Primnox Code.** A session in a folder of yours: it reads, edits, runs commands, looks at the page it built and shows every change. You decide what it may do without asking.
- **Take things apart.** In a Code session: how a finished program, app, website or firmware works inside, with [REA](https://github.com/morluto/rea) by morluto built in.
- **Learn.** Ask to be taught something and get a lesson that is drawn as it is explained. Code works out each drawing, so a picture can't disagree with what the algorithm does.
- **Use your apps** (Windows, experimental). Primnox works a window for you after you say yes to that window. Holding **Esc** takes control back.
- **Run code.** Python, Node and shell, shut in by the operating system: a Windows AppContainer, or bubblewrap on Linux. Where there is neither, it doesn't run.
- **Read what you connect.** GitHub, Google, Notion, Slack and the web. It can't send or change anything there.
- **Any model.** Ollama and other local ones, any service that speaks OpenAI's or Anthropic's API, or a ChatGPT subscription you already pay for, through Codex. In Code, Antigravity can do the work as itself, on your own Google plan, and Claude Code on your own API key.
- **Elsewhere.** In a [terminal](documentation/pages/cli.md), in a browser as [Primnox Web](documentation/pages/web.md), or from a browser on [your own PC](documentation/pages/remote-control.md).

## Privacy and security

- **The Privacy Mirror.** Before a chat goes to a hosted model, names, emails, phone numbers, cards, keys and addresses are swapped for placeholders on your computer, and swapped back in the reply. You see what was swapped. Code sessions don't use it: there a hosted model gets your files as they are.
- **Encrypted, if you turn it on.** The database is encrypted on the disk while the app is open too, with a key made from 12 words that only you have.
- **Only on your machine.** The engine listens on `127.0.0.1` and nowhere else.
- **One sign-in.** With your email or GitHub, once. After that Primnox opens offline.

**What isn't good enough yet:** the Mirror misses some. In our own test of 560 hard cases about 1 in 35 details got through, mostly less common names in Indian scripts and names with an ending stuck to them. [Known limits](documentation/pages/known-limits.md) lists this and everything else that doesn't work well enough. Found a hole? [Tell us](documentation/pages/security.md).

---

## Run it from source

You need Python 3.11 or newer and Node 22.22 or newer.

```bash
cd backend
pip install -r requirements.txt
python run.py            # the engine, on 127.0.0.1:4109
```

```bash
cd frontend
npm install
npm run dev              # the interface, on http://localhost:5273
```

`npm run tauri:dev` opens the desktop window instead (it needs Rust). `python run_echo.py` starts the engine with a stand-in model: no network, no key.

Tests: `python -m pytest -q` in `backend/`, `npx tsc --noEmit` and `npx vitest run` in `frontend/`. More in [Tests](documentation/pages/testing.md).

## Where to read on

| | |
|---|---|
| [documentation/](documentation/) | **How to use Primnox**, all of Code, a full reference, and how it works inside. `node documentation/build.mjs` makes the site |
| [CHANGELOG.md](CHANGELOG.md) | What changed, release by release |
| [docs/todo.md](docs/todo.md) | What is open, in order |
| [PRODUCT.md](PRODUCT.md) | What Primnox is for, its four claims, and where each falls short |
| [DESIGN.md](DESIGN.md) | How it looks and moves |
| [docs/](docs/) | The runtime's specification, the reasons behind it, audits and measurements |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Reporting a bug, sending a change |

## Built on the work of others

[REA](https://github.com/morluto/rea) by morluto (MIT), whole and unmodified, with [Frida](https://frida.re) and [Node.js](https://nodejs.org) to run it; [whisper.cpp](https://github.com/ggml-org/whisper.cpp) by Georgi Gerganov (MIT); and skills by Anthropic, Jesse Vincent, Matt Pocock, Addy Osmani, Trail of Bits (CC BY-SA 4.0), Zara Zhang, Emil Kowalski, Peilin Wu and others. [All of them, with their licences](documentation/pages/credits.md).

Primnox is under the [Business Source License 1.1](LICENSE): free for any non-commercial use, and AGPL v3 from 2029-06-30.
