---
title: What leaves your device
summary: Exactly which text goes to a provider, what is replaced before it does, and where the line is drawn.
order: 3
---

# What leaves your device

Primnox runs on your machine and talks to whichever provider you configured.
Whether anything leaves at all depends on which one that is, and the distinction
is enforced in code rather than promised in a settings screen.

## On-device providers

Ollama, LM Studio, llama.cpp, and anything else running on this computer.

Nothing leaves. The conversation, your documents, the knowledge graph, memory —
all of it stays in `primnox.db` on your disk and the model reads it over
loopback. There is no network request to scrub, so nothing is scrubbed: applying
pseudonymization to a request that never leaves would cost accuracy and buy
nothing.

## Cloud providers

Anthropic, OpenAI, and the other 300-odd hosted entries.

The prompt goes to their servers. That is what calling an API means, and no
amount of local processing changes it. What Primnox controls is *what the prompt
contains*.

The **Privacy Mirror** is off until you switch it on, in Settings › Privacy & Security.
With it on, before any outbound call, it replaces personal data with
consistent placeholders: names, email addresses, phone numbers, and similar
identifiers become stable stand-ins. The model sees the structure of what you
asked without the identifying detail. When the reply streams back, the
placeholders are swapped for the real values before a single token reaches your
screen — so you never see the substitution and the model never sees the original.

Both directions happen at one place in the code, deliberately. A caller that
scrubbed the request and rehydrated the reply itself would be a second
implementation that could drift out of sync with the first.

Code sessions are the exception. What they send to a hosted model (your request,
the files read, attached pictures, command output, and any remembered facts
added to it) goes unchanged. For a project with private data in it, use a local
model.

You can see exactly what was substituted for any turn: the reveal appears in the
conversation itself, on the machine, and is sent nowhere.

## The gateway on localhost is not local

A gateway such as LiteLLM, or the bridge to a ChatGPT plan, runs on `127.0.0.1`
and forwards your request to a hosted provider a millisecond later. The URL says
loopback. The destination is somebody else's server.

Primnox classifies a provider by what it *is*, not where it listens. An entry
marked as a gateway is treated exactly like a cloud provider: the Privacy Mirror
applies, and a local session will not fall back to it. Getting this wrong would
have meant scrubbing was silently skipped for prompts that left the machine
immediately afterward, which is why there is a test that fails if it regresses.

## Update checks

The desktop app asks whether a newer Primnox has been published: when it
starts, every hour, and when you come back to it. The request is a plain download of one small
public file, `latest.json`, from Primnox's own downloads on Cloudflare
(`downloads.primnox.workers.dev`), or from `github.com/Primnox/public` when those
don't answer. It carries nothing about you or your conversations — only what any download carries: your IP
address, and a user agent naming the updater.

A new version downloads in the background from the same place and is checked
against Primnox's signing key before it may install. Installing always waits
for you. Settings › About › Updates turns the automatic checks off; the
**Check for updates** button still works when you want it.

## Replies Primnox pays for

With AI credits, Primnox pays for your replies during the beta, and the app tells
it how each of those went: the model, how long it took, how many tokens, and
whether it failed. Never what you wrote, never the answer, and nothing from an
incognito chat. It says so once on this PC before the first is sent. Settings ›
Account › Beta turns it off, and the replies go on as before.

## The models Primnox downloads

Two small models find memories by meaning and pick the tools a message needs
(about 160 MB). They are downloaded once, from the same Cloudflare address, or from
Hugging Face when it doesn't answer. The one that finds names and addresses for the
Privacy Mirror (about 370 MB) is downloaded the same way, when you switch the Mirror on. Each file is used only if it is exactly the one Primnox
knows. Nothing you wrote is part of the request. They run on this PC.

With the Privacy Mirror on, until it has its model, messages to cloud models are not sent. If
you chose to go without it, they are, and only what has a fixed form is hidden:
emails, phone numbers, cards, keys. Names and addresses go out as you wrote them.
Settings › Privacy & Security › Detection model changes that.

## Opening pages, folders and documents

When you ask Primnox to show you something — "search youtube for lofi", "open my
screenshots folder" — it opens it in the app you already use for it: a web
address in your default browser, a folder in File Explorer, a document in its
usual program. A web page then loads exactly as if you had clicked a link, so it
is your browser, signed in as you, that makes the request. Primnox asks before
every one, and it never opens a program, script or shortcut this way.

## What is never sent

- **Your API keys**, to anywhere other than the provider they belong to. They
  live in the Windows Credential Manager, one entry per profile, and are never
  written to the database and never returned to the interface — not even masked.
- **Telemetry.** There is none. No usage reporting, no crash uploads, no
  analytics endpoint.
- **Your database.** `primnox.db` is never uploaded anywhere by Primnox.
- **Your usage.** Replies, tokens and costs are counted from
  your own database, on this machine, and shown only to you.
- **Provider exports.** The export in Settings deliberately contains no keys, so
  the file is safe to mail to yourself or attach to a bug report.

## What routing sends

Failover means a turn can reach a provider other than the one you picked. Two
rules bound that:

A local session never falls back to a cloud provider, however badly the local
one is failing. Cloud → local is allowed, because it only reduces what leaves.

And a cloud fallback receives the *same scrubbed payload* as the first attempt —
scrubbed once for the whole chain, not re-derived per provider, so two providers
can never see two different versions of your prompt.

## Turning scrubbing on and off

Settings › Privacy & Security. It is off by default. If you had Primnox when it was
still on by itself, it stays on until you switch it off.

Off, your text goes to a hosted model verbatim, and a model that can see gets the
pictures you attach. On, personal details in the text are replaced, but nothing can be
replaced in a picture, so a message with a picture isn't sent to a hosted model and
Primnox says why. It can also confuse a model on tasks that are genuinely about names.
