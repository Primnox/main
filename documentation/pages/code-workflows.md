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

## Two things at once

Start a second session on a branch of its own. The two work in separate folders. `/worktree` merges the branch back or removes it.
