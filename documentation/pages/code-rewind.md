---
title: Go back
lead: Put files, or the conversation, back to how they were.
---
Press <kbd>Esc</kbd> twice in an empty box, type `/rewind`, or use **Rewind** on any request. Choose what goes back:

- **Files:** as they were before that request
- **Conversation:** a new session that ends there, with your request back in the box
- **Both**

You see which files will change before anything happens.

## What it won't do

- **Overwrite your work.** A file you changed after Primnox did is listed and left alone, unless you say otherwise.
- **Undo commands.** Only Primnox's own edits are recorded, and the files a command deleted or put back by git in [Auto](code-permissions.html#auto) without asking you. What `npm install` or a script changed stays.

It isn't a replacement for git: commit what you want to keep.

## Try another way

`/fork` copies the conversation into a new session, so you can try something else and keep this one. `/compact` writes a summary and goes on in a fresh session, for when the old one is long. The rules you gave ("don't commit without asking") and what was tried and didn't work go along.

`/context` shows how full the model's window is, and with what.
