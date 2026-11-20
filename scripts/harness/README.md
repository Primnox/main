# Memory and computer-use harness

Drives a **running** Primnox (the installed app, by default) over HTTP exactly
as the UI does, with whatever model the app is set to, and grades what
happened from ground truth.

```
python -m scripts.harness                      # both suites, app on :4109
python -m scripts.harness --suite memory
python -m scripts.harness --suite cua --only play
python -m scripts.harness --out report.json
```

## Why it exists

On 2026-09-26 a user asked the installed 2.0.0-alpha to play a song in
Spotify. Over eleven turns it refused, asked which app, offered to control the
window, heard "yes" and said it had no request, and showed its own tool-call
markup. Every unit test passed, because every layer was right on its own:

| Layer | What went wrong | Seen only end to end because… |
|---|---|---|
| Model route | OmniRoute's `auto/best-free` served a web bridge that forwards only the last message | Primnox sent full history; the 200 looked fine |
| Privacy Mirror | `spotify` scrubbed as a US STATE, then in every later turn | Each turn's scrub was "correct" in isolation |
| Tool classifier | "play … in spotify" hid the desktop tools | The regex had tests — for other phrasings |
| Tool parser | DeepSeek's own DSML markup shown raw | Only that model emits it |

So the harness runs real conversations through all of those at once.

## What it checks

**Invariants, on every turn:** the turn completed; no protocol markup in the
reply; no app name in the scrub map; no action claimed ("it has been paused")
in a turn that called no tool; and, once there is context, no "I have no
earlier context / your message is just 'yes'" reply.

**Memory suite (9):** a fact recalled after filler, and after six turns; a
bare "yes" treated as the answer to the assistant's own offer; a scrubbed name
and a preference carried across turns; a correction replacing the old fact;
an email coming back exactly (Privacy Mirror round trip); an app name
surviving across turns; an answered `ask_user` question not asked again; a
fact told in one chat known in the next (long-term memory).

**CUA suite (6):** small Windows Forms windows the harness owns
(`Harness Player`, `Harness Notes`, a `Decoy Radio`) write their state to a
file, so "Play was pressed" and "the text is in the box" are facts, not
claims. Play; ask-then-yes; type into a box; play then pause; a denied
permission leaves the window untouched and the reply does not pretend; the
right window pressed, the decoy left alone. The simulated user grants control
of the named window only.

**Sandbox suite (2):** `2**20` computed by `run_python` (once scrubbed to
`§AMOUNT_1§`), and pandas importing inside the AppContainer.

## Notes

- It costs whatever your configured model costs per turn. On a free web
  route or a local Ollama model it costs nothing; set
  `PRIMNOX_HARNESS_TURN_TIMEOUT=900` for a local model on CPU.
- Conversations it creates are **archived**, not deleted. Every memory that
  appears while a scenario runs is deleted when it ends, pass, fail or crash
  (`run_scenario`), so your own memory is left as it was found.
- Replies are expected to be short: scenarios that ask for "just the code" or
  "one word" fail a paragraph (`short()`).
- Study drawings are checked from their data by `python -m scripts.harness.drawing`
  (off-canvas, overlap, unreadably small text, spill, dangling links, squashed
  frames, long captions), with a text form and PNGs to look at.
- The CUA suite puts windows on screen and the agent may move the pointer —
  don't use the machine while it runs.
- `backend/tests/test_harness_invariants.py` pins the detectors offline
  against the replies that motivated them.
- The app also guards the memory failure at runtime:
  `backend/primnox2/models/memory_probe.py` probes each route once and folds
  the conversation into one message for a route that forgets. Settings →
  Models → Run connection test reports the verdict.
