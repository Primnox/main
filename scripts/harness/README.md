# Memory and computer-use harness

Drives a **running** Primnox (the installed app, by default) over HTTP exactly
as the UI does, against a **web-bridge model**, and grades what happened from
ground truth.

```
python -m scripts.harness                      # both suites, if the app's model is a web route
python -m scripts.harness --model deepseek-web/deepseek-v4-flash
python -m scripts.harness --suite memory --model qwen-web/qwen3-max
python -m scripts.harness --suite cua --only play --out report.json
```

**Web routes only.** A web route is an OmniRoute provider that drives a chat
website instead of an API — its name contains `web` (`deepseek-web`, `ds-web`,
`copilot-web`, `gemini-web`, `gweb`, `qwen-web`, `zai-web`, …). Those are the
routes that lost the conversation, and the harness refuses anything else.
`--model` switches the app to a web model for the run and restores your
setting afterwards.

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
reply; no app name in the scrub map; and, once there is context, no "I have
no earlier context / your message is just 'yes'" reply.

**Memory suite:** a fact recalled after filler; a bare "yes" treated as the
answer to the assistant's own offer; a scrubbed name and a preference carried
across turns; an answered `ask_user` question not asked again; a fact told in
one chat known in the next (long-term memory).

**CUA suite:** small Tk windows the harness owns (`Harness Player`,
`Harness Notes`) write their state to a file, so "the Play button was pressed"
and "the text is in the box" are facts, not claims. The simulated user grants
control of those windows only.

## Notes

- It costs whatever your configured model costs per turn (the memory suite is
  ~12 turns).
- Conversations it creates are **archived**, not deleted; memories it plants
  are forgotten.
- The CUA suite puts windows on screen and the agent may move the pointer —
  don't use the machine while it runs.
- `backend/tests/test_harness_invariants.py` pins the detectors offline
  against the replies that motivated them.
- The app also guards the memory failure at runtime:
  `backend/primnox2/models/memory_probe.py` probes each route once and folds
  the conversation into one message for a route that forgets. Settings →
  Models → Run connection test reports the verdict.
