---
name: find-the-cause
description: finding out why something in a program goes wrong, before changing it
title: Finding a bug's cause
example: Find the bug: my date parser is a day off for some people
triggers: debug this, debug my, debug the, help me debug, debugging this, find the bug, find this bug, find a bug, fix this bug, fix the bug, fix a bug, bug in my, bug in this, bug in the, there's a bug, why does this fail, why is this failing, why does my code, why doesn't my code, why is my code, why does my build, why does my test, code crashes, app crashes, app keeps crashing, build keeps failing, build keep crashing, server crashes, server keeps crashing, crashes on startup, crashes when i, flaky test, failing test, test fails, tests fail, test keeps failing, tests keep failing, root cause, stack trace, traceback, throws an error, works on my machine, works locally, race condition in, memory leak, segfault, segmentation fault, git bisect
quiet: yes
topic: code
---

# Finding a bug's cause

A change made before the cause is known hides the bug or moves it. Find the cause, prove it, then change one place.

**If the answer is plain from the error and the lines it names,** say it, fix it, check it. The steps below are for when it isn't.

## 1. Make it happen on demand

Get **one command that fails because of this bug** and will pass once it is fixed. Most of the work is here.

- Read the whole error first, to the last line. It often names the file, the line and the value.
- Cheapest first: a failing test; a request to the running server; the program with a small input; the page in the browser (`code_browser`, `code_page`).
- It must fail with what the user described, not with something else nearby.
- Make it fast and the same every time: fix the clock, the random seed and the data.
- **Only sometimes?** Run it a hundred times, add load, add a short wait where two things could meet, until it fails often enough to work with.

Then cut it down: take away input, settings and steps one at a time while it still fails.

**Can't make it happen?** Say what you tried, and ask for one thing: the log, the exact steps, or the file. In a chat with only a piece of code, say that you are reading and haven't run it, and give the check that would settle it.

## 2. Find where it goes wrong

- **What changed?** `git log` and `git diff` around the time it started. If an old version works, `git bisect run` with your command finds the change.
- **Follow the wrong value back.** Where it shows is seldom where it starts. Ask who passed it in, and again, until the first place it is wrong.
- **Across several parts,** print what goes in and what comes out at each border, once. That says which part, before you look inside it.
- **Compare with something like it that works,** and list every difference, also those that can't matter.

## 3. Test one idea at a time

Write down three possible causes, the likeliest first, each with what you would see if it were true. Test with the smallest look or change, one at a time, and undo what didn't help.

Mark every line you add for looking with one odd word, like `DBG7`, so that one search finds them all later.

**Three fixes that didn't hold** mean the idea of the problem is wrong, or the design is. Stop, say so, and ask before a fourth.

## 4. Fix it where it starts

- Turn your failing command into a test and watch it fail. Fix. Watch it pass. Then run the rest of the tests.
- The fix goes where the wrong value starts, not where it was noticed. No other tidying in the same change.
- Look for the same mistake elsewhere: a wrong pattern is seldom written once.
- A longer wait is no fix for a race: wait for the thing itself.
- Take out what you marked.

## Tell the user

What was wrong, in one sentence they can repeat. Why it showed when it did. What you changed, and what you ran to know it. If you didn't find it, say what you ruled out: that is worth something too.

**Never print keys, tokens or passwords** from logs or settings: write `<hidden>`.

*Built on systematic-debugging by Jesse Vincent (github.com/obra/superpowers) and diagnosing-bugs by Matt Pocock (github.com/mattpocock/skills), both MIT.*
