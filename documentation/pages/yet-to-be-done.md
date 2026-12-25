---
title: Yet to be done
lead: What's being built next, in order. None of it is in a download yet.
---
## Next

- **A real-model test set.** The checks run against DeepSeek, Claude, GPT and Gemini before 2.0.0-alpha.4 (a deck, a CSV, an 84-slide deck, a picture, a PDF, data, an app, memory, the web, a Code fix, a `!` command), made into one script that can be run again before every release.

- **The next release.** What has been built since 2.0.0-alpha.4 isn't in a download yet: to-dos, reminders, calendars by link, new cards, three styles, the new memory, and a third of the memory use. [Calendar and notes](notes-and-calendar.html) and [Memory](memory.html) describe them as they will be.
- **Downloads from two places.** Updates come from GitHub alone. They will come from Cloudflare first, and from GitHub when that can't be reached.

## Then

- **What a task really cost.** Primnox records whether a turn worked (tests passed, you corrected it, it was retried), so Usage can show the cost of each finished task, and retries and tool descriptions apart.
- **Long chats that keep the thread.** When older messages are summarised, the goal, the decisions, the files changed and what's left are kept as a list beside the summary.
- **Starting over in Primnox Web.** Somebody who has lost both the passphrase and the recovery words can't use that account again.
- **Primnox says when it fails.** A weekly look at stopped and failed replies on your own computer, with the reason for each.
- **Tools that say what they touch.** Each tool names its effects (reads files, writes files, uses the network, sends something), and permission rules can match on them.

## Later

- **Plans Primnox runs itself**, with helpers that wait on each other, priorities and a budget set aside per task.
- **Learning which model does what best**, from how past turns went.
- **Each helper given only the evidence it needs**, not whole documents.
- **Videos checked frame by frame** before they're saved.
- **Desktop control that looks only at what changed** on screen.
- **An interrupted turn picked up** where it stopped.
- **A smaller download**, with the models for memory search fetched when they are first needed.

Some speed-ups only apply when Primnox runs a model on your own graphics card (a smaller cache per token, a draft model proposing words for a bigger one to check). They come with Primnox's own model serving, not before. What already exists is in [Known limits](known-limits.html) and the CHANGELOG.
