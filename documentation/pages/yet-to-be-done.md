---
title: Yet to be done
lead: What's being built next, in order. None of it is in a download yet.
---
## Next

- **Files that stay between steps.** Each time Primnox runs Python it starts in a new folder, so a long job that renders in parts can't join them at the end. Files made earlier in the same answer will be there.
- **A real-model test set.** The checks run against DeepSeek, Claude, GPT and Gemini before 2.0.0-alpha.4 (a deck, a CSV, an 84-slide deck, a picture, a PDF, data, an app, memory, the web, a Code fix, a `!` command), made into one script that can be run again before every release.
- **A stronger model when it counts.** When a Code fix still fails its tests twice, Primnox offers the same turn on a stronger model.
- **Thinking matched to the task.** Quick edits and questions get quick answers; plans and changes across many files get more thought, without "think hard".
- **Faster steps.** One connection kept open per model, instead of a new one every step.
- **Exact search** over all your chats and documents.

## Then

- **What a task really cost.** Primnox records whether a turn worked (tests passed, you corrected it, it was retried), so Usage can show the cost of each finished task, and retries and tool descriptions apart.
- **Long chats that keep the thread.** When older messages are summarised, the goal, the decisions, the files changed and what's left are kept as a list beside the summary.
- **Tools that say what they touch.** Each tool names its effects (reads files, writes files, uses the network, sends something), and permission rules can match on them.
- **Reads side by side.** Several reads in one step run at the same time.
- **Fewer Privacy Mirror mistakes in code.** Words like "sans" and "Pomodoro" left alone.

## Later

- **Plans Primnox runs itself**, with helpers that wait on each other, priorities and a budget set aside per task.
- **Learning which model does what best**, from how past turns went.
- **Each helper given only the evidence it needs**, not whole documents.
- **Videos checked frame by frame** before they're saved.
- **Desktop control that looks only at what changed** on screen.
- **An interrupted turn picked up** where it stopped.
- **A smaller installer**, with models downloaded on first launch.

Some speed-ups only apply when Primnox runs a model on your own graphics card (a smaller cache per token, a draft model proposing words for a bigger one to check). They come with Primnox's own model serving, not before. What already exists is in [Known limits](known-limits.html) and the CHANGELOG.
