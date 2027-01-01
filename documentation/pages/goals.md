---
title: Goals, schedules and races
nav: Keep going until it's done
lead: Let Primnox work without you pressing Enter each time.
---
## Work until something is true

```text
/goal every test in tests/auth passes and the types are clean
```

After each reply, Primnox checks whether the goal is met. It looks at what the tools really returned: a claim that the tests pass, with no test run behind it, doesn't count. If something is missing, it goes on, and you see each round as an ordinary message.

![A Code session with a goal above the message box. It is checking whether the goal is met.](assets/img/goal.png)

The line above the box shows the goal, the round and what is still missing. It stops by itself when:

- the goal is met
- you stop a reply, or a reply fails. **Go on** picks it up again.
- it has been 20 rounds
- the model can't tell whether it is met

`/goal` alone says where it is, and `/goal clear` ends it.

:::tip
Write a goal something can prove: "`npm test` passes", not "the code is good". Say what must not happen as well: "without deleting any tests".
:::

A goal gives no extra permission. A command that asks still asks, so for a long run choose [**Auto**](code-permissions.html#auto), or allow your test command in [the project's rules](code-permissions.html#rules-for-a-project).

## Run something again and again

```text
/loop 15m run the tests and fix what fails
/loop 1h check the open pull request until "ALL GREEN"
```

The second one stops when a reply contains those words. `/schedules` lists what is running and can also:

- start when files change (`src/**`), a few seconds after the last save
- stop after a number of runs

The shortest interval is one minute and the longest a week. A run never starts while the session is busy. Schedules work only while Primnox is running, which on Windows can be [without its window](settings.html#general); one that came due while it was closed runs once when you open it.

## Race a few models

```text
/race rewrite the importer to stream the file
```

Two to four of your models get the same request, each on a branch in a folder of its own. Compare what each changed, open any of them and go on with it, then keep one: it is merged, and the others are removed. The project has to be a git repository with at least one commit.
