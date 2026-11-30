# Project P film: where things stand (2026-11-30)

## What exists
- **Music and sound** (the user likes it, keep it): `audio/score.py` builds it; renders in `out/` (not in git).
- **Version 1, code-drawn picture:** finished 5:00 film, `out/film/`. The user found it looked AI or computer-made.
- **Version 2, real footage** (ESA/Hubble, NASA, public-domain archive, Mixkit and Coverr stock): finished 5:00 film,
  `out/realcut/`. The user said it doesn't feel like one film, is slow, and isn't their idea. Scripts are in `realcut/`.

## The user's idea
One continuous camera flight, like the Varanasi title teaser: from the universe, to Earth, then the human journey,
ending on the Project P end screen. The user wants it exciting, not slow. Plan: a **60-90 s teaser**, not 5:00.

## The new plan: generate the continuous flight with Wan 2.2 (TI2V-5B) on the user's PC
- The user's PC: AMD RX 9060 XT 16 GB, 32 GB RAM. The OS is not confirmed yet (Windows assumed).
- The user runs ComfyUI (the AMD build) with the **Wan 2.2 5B** template. Settings: 1280x704, 121 frames (5 s at 24 fps).
  Expect about 10-30 min per clip on this card (an estimate).
- About 12-18 clips of 5 s, chained: the last frame of each clip is the start image of the next, so the camera never cuts.
- Claude writes the prompts per clip, then edits the user's clips, cuts the existing music to the new length, and adds
  the end screen (`visuals/endscreen.*`, the mark, PROJECT P, COMING SOON).
- First test prompt has been given (a slow glide through deep space, lavender light). Waiting for the user's result:
  how long it took and how it looks.

## Rules from the user
- Never add fake camera moves to footage; edit professionally.
- Keep explanations very short and simple; the user gets overwhelmed by long messages.
- Tokens are limited: use Sonnet sub-agents for heavy footage review.
- Faces in footage are allowed.
