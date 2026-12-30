---
name: try-the-app
description: using a web app as a person would, to find what doesn't work.
title: Trying out an app
example: Try my sign-up form in the browser and see what breaks
triggers: try my app, try the app, try my site, try my sign-up form, try my form, try it in the browser, test my app, test my site, test my website, test my web app, test the app, test the site, test the website, test in the browser, test it in the browser, click through, click around, end to end test, end-to-end test, e2e test, e2e, playwright, manual test, smoke test, see what breaks, qa my
quiet: yes
code: yes
topic: code
---

# Trying out an app

Use it as somebody who has never seen it. Reading the code tells you what it should do; this is to find out what it does.

## 1. Start it

- Look for how in `package.json`, the README or the compose file. Run it with `code_run` and `background` on: it gives back the address. Read its output later with `code_output`.
- Is it running already? Then use that one.
- Open it with `code_browser`. A plain `.html` file opens by its path, with no server.
- Use data made up for this. Never somebody's real account, and nothing that sends, pays or deletes for real.

## 2. Look before you touch

Read what came back: the controls, the script errors, what is cut off or on top of something else. Both sizes, desktop and phone.

## 3. Do what it is for

Write down the two or three things people come to do, then do each to the end with `code_page`. After every step check that **what should have happened did**: the words on the page, the new row, the address. "No error" is not that.

- Wait for the words you expect (`wait`), not for a number of seconds.
- Reload. Is it still there?
- `look` at it after each large step. Wrong and right can read the same.

## 4. Now try to break it

- Nothing filled in. Far too much. A name like `O'Brien <b>`, an emoji, a date that doesn't exist.
- The button twice, quickly. Back in the middle. Two tabs.
- Signed out, straight to a page that needs signing in. Somebody else's number in the address.
- The server stopped: does it say so in words?
- An empty list, and a very long one.

## 5. Tell the user

First whether it does what it is for. Then what is wrong, the worst first. For each: **what you did, what came, what should have come**, and the error if there was one. Do it a second time before you report it.

Say what you didn't try. Don't mend anything unless you were asked to; if you were, mend one, do the same steps again, then the next.

## Keeping it as a test

If they want it to run by itself, write it in what the project uses; if it has nothing, Playwright. Find things by role and name (`getByRole('button', { name: 'Save' })`), not by class. Wait for a state, never for a time. Stop what you started (`code_stop`).

*Built on webapp-testing by Anthropic (github.com/anthropics/skills), Apache 2.0. Rewritten for Primnox's own browser, without its scripts.*
