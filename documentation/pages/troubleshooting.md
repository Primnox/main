---
title: Troubleshooting
lead: What to check when something doesn't work, in the order that finds it fastest.
---
## Check the engine first

Primnox is two parts: the window, and an engine on your computer that does the work. If the window says it can't reach it, ask the engine how it is:

```powershell
curl.exe http://127.0.0.1:4109/health
```

An answer with `"ok":true` means it is running, and names the model, the sandbox and the tools it has. No answer means it isn't: close Primnox and open it again. Its log is `logs\backend.log` in [the data folder](files.html).

With the terminal client, `primnox doctor` checks the engine and the model services it needs.

## The model doesn't answer

| What you see | What it means |
|---|---|
| **That API key was rejected** | The key is wrong or was withdrawn. Put it in again in **Settings › Models**. |
| **This chat is too long for the model** | Start a new chat, remove files, or choose a model with a larger window. |
| A countdown | The service limited you. Short limits are waited out by themselves; a daily one says so. |
| **Waiting for the local model** | Another reply is using it. Yours is next in line. |
| **The model declined to answer** | Rewording, or another model, may help. |

To find out whether the fault is Primnox's or the service's, switch on **Settings › Advanced › Use the echo provider**. It needs no network and no key: if a message comes back, Primnox works and the service doesn't.

## Something couldn't be shown

If one message, file or page can't be drawn, only that place says so; the rest of Primnox still works and nothing you saved is changed.

| What you see | What to do |
|---|---|
| **This page ran into a problem** | Press **Try again**, or open another page. |
| **This page didn't load** | You were offline, or Primnox was updated while it was open. Press **Reload**. |
| **Shown as plain text** under a reply | The reply nests too deep to lay out, usually because the model went round in circles. Ask again. |
| **Something in this message couldn't be shown** | Its words are there as plain text. Press **Try again**. |
| **Couldn't load** your notes, files, memory or settings | Primnox's background service is starting again or stopped. Nothing is lost: give it a moment and press **Try again**. If it stays, close Primnox and open it again. |

## Code won't run

The sandbox needs Windows, or Linux with `bubblewrap` installed. Without either, Primnox refuses to run code and doesn't run it unprotected. **Settings › General › Code sandbox** says which one you have.

If a PDF, Word file, chart, data or video request fails, or Primnox says a library isn't installed, open **Settings › General › Python libraries** and press **Install**. It needs Python from python.org with pip, which the python.org installer includes.

Code in the sandbox has no network and can't see your folders. That is on purpose: use [Code](code.html) for work on your own files.

## A hook or a rule doesn't apply

In a Code session, `/hooks` shows what is in force. A project's own allow rules, hooks and servers wait for your approval, and wait again whenever their text changes. See [Hooks](hooks.html).

## A chat is missing

- Incognito chats are never saved, and end when Primnox closes.
- Archived chats are out of the sidebar, not gone. The **…** menu beside **Chats** shows them.

- On a new computer, or after a disk was replaced, [bring your backup back](privacy.html#bring-a-backup-back).

## Report a problem

Say what you did, what happened and what you expected, and add the end of `backend.log`. Read it before you send it: it can name your files.
