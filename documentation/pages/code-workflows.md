---
title: Ways to work
lead: What to ask for, and what makes the result better.
---
## Get to know a project

```text
How does a request get from the button to the database? Name the files.
```

For a broad question Primnox can send up to three helpers to look around at once. They can only read, and what they read doesn't fill your session.

`/init` writes a `PRIMNOX.md` with how the project is built, run and tested, so the next session starts knowing it.

## Plan, then build

Use **Plan mode** for anything you would want to think about first. Primnox reads, then answers with a checklist that names the files each step touches. Change it in words until it's right, then have it built.

## Fix a bug

Give it what you have: the error, how to make it happen, when it started.

```text
Saving a profile with no photo gives a 500. Here's the log. Make a test that fails first, then fix it.
```

A test that fails first is the best thing you can ask for. It proves the bug was found, and then that it is gone.

## Have it check itself

Set **Check after changes** in the folder menu under the box: `npm run lint`, `python -m pytest -q`, whatever your project has. Primnox runs it when it is about to finish, fixes what it broke, and says plainly what still fails.

If the check still fails after two tries to fix it, Primnox says so and offers to go on with another of your models.

## Review

`/review` looks for bugs in uncommitted changes, a branch, one commit, or whatever you describe. `/security-review` looks for security problems only. `/simplify` makes the change smaller without changing what it does.

To review every commit before it is made:

```powershell
primnox review --install-hook
```

## See it working

`/run` starts your app, opens it in the browser beside the session, and checks that the change works there and not only in the tests.

## Commit and open a pull request

In **Changes**, tick the files and press **Commit**. A message is drafted in your repository's own style for you to edit. From there you can push and open a pull request; it uses your GitHub command-line sign-in.

## Ask without disturbing it

`/btw why did we drop the cache?` answers from the session and adds nothing to it. `/recap` says where the session is in a sentence or two.

## One big change, many sessions

```text
/batch move every form to the new input
```

Primnox looks around, splits the change into 2 to 20 parts, and shows you them. If you agree, each part gets a session and a copy of the project of its own. They work at the same time, and a board in your session shows how they do.

Nothing reaches your project until you press **Merge**, for one part or for all. A part that clashes with another is named and kept, so you can open it. This needs a git repository, and your own changes committed before you merge.

## Work across two folders

`/add-dir ../shared-library` lets this session read and change files there too, with the same approvals. The other folder's own hooks and servers are not started.

If Primnox needs a folder outside the session, it asks you to add it, naming the folder, whatever your approval mode. It never asks for the folder where Primnox keeps its own data.

## Two things at once

Start a second session on a branch of its own. The two work in separate folders. `/worktree` merges the branch back or removes it.

## Look back, and fix the setup

- `/doctor` checks what Code needs here (model, git, instructions, rules, hooks, servers) and offers a fix for each thing that is wrong.
- `/insights` shows how you used Code in the last 7, 30 or 90 days, counted on your computer, and what would help.
- `/fewer-permission-prompts` lists commands you keep approving, so you can stop being asked.
- `/focus` hides the steps and shows only requests and answers.
