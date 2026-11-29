# Project P film

The 5:00 film, without the narration: all 20 picture clips, the end screen, music, ambience, effects and
the two end bells, built to the production bible. The voice drops into the gaps left for it.

## Files (rendered into `out/`, not kept in git)

| File | What it is |
|---|---|
| `project_p_music_and_effects.wav` | Full 5:00 mix without narration. 48 kHz, 24-bit, -25 LUFS integrated, peak -3.5 dBFS |
| `project_p_music_and_effects_ducked_for_vo.wav` | The same mix, pre-ducked 8 dB under the *estimated* narration timing. For temp edits only; re-duck against the real voice |
| `stems/project_p_{music,ambience,effects,bells}.wav` | Four stems that sum exactly to the mix. Use these in the edit (tracks A2, A3, A4) |
| `oneshots/*.wav` | Every repeated effect as a single file (press thump, creak, relay click, drips, bells…), so they can be slid onto the real picture |
| `project_p_subtitles_estimated.srt` | Subtitles from the estimated narration timing. Re-time after recording |
| `project_p_timing_animatic.mp4` | 720p check: scene labels, subtitles and the ducked mix, to judge pacing before the clips exist |
| `project_p_music_and_effects_preview.mp3` | Listening copy |

Rebuild: fetch VSCO 2 CE (see below), then

```
VSCO_DIR=/path/to/VSCO-2-CE python3 audio/score.py out
python3 audio/preview.py out /path/to/fonts   # folder holding InterDisplay-Light.ttf
```

## How it was made, so it does not sound synthetic

- **Instruments are real recordings:** upright piano, harp, cello and violin sections, solo contrabass (bowed and
  pizzicato), tubular bells, vibraphone, triangle and log drum from VSCO 2 Community Edition.
- **Drones and pads come from those same recordings**, slowed 5 to 28 times with spectral stretching. They breathe
  like bowed strings because they are bowed strings. There are no synth oscillators except a quiet 55 Hz sub under
  clips 1 to 4, with its 110 and 165 Hz harmonics so the drone still reads on phone speakers.
- **Effects are physical models, not stock tones:** fire as roar, hiss and random crackle bursts; a drop as an impact
  plus a rising bubble resonance; wood creak as friction stick-slip through beam resonances; a quill as irregular
  nib micro-impacts; telegraph clicks as struck metal and wood modes; radio tuning as static with heterodyne
  whistles; the crowd as 40 voices with moving vowel formants; crickets as gated 4–5 kHz chirps.
- **Acoustic spaces** are generated reverbs with frequency-dependent decay (highs die first, as in real rooms):
  hall, space, cave, small room, studio and an open valley for the savanna.
- Small random timing and level variation on every repeated hit, plus alternate round-robin samples.

## Musical outline

Key centre A, drone on A1 with the fifth (E2) entering in clip 2.

- **Motif:** E4 → B4 → A4 on piano. First heard in clip 5, then in clips 6 (cave reverb) and 7, and slowed in clip 19 (4:32, 4:35, 4:39).
- **Pulse:** real contrabass pizzicato, on a tempo map:
  - 60 bpm from 2:15
  - rising to 80 bpm by 2:50
  - fading out at 3:15 (clip 14, where the music drops away)
  - back at 3:30, accelerating to 100 bpm at the 3:44 swell
  - ducked under the crowd, then out by 4:00
- **End:** everything is out by 4:43.5. Room tone sits at -60 dBFS until the first bell. The bells are E5 at 4:47.000
  and B5 at 4:48.500, then a warm A-major string pad from 4:50.5, fading 4:58–5:00.

## Changes from the bible, and why

1. **Press thump every 2.0 s, not 1.5 s.** 1.5 s is 40 bpm against the 60 bpm pulse, a 2:3 clash. Now every
   thump lands on every other pulse beat (2:16, 2:18 … 2:28).
2. **Line 19 starts at 4:30.5, not 4:31.** At the bible's own pace (2 words/s, 0.7 s between sentences, plus the
   written beat) it runs 13.2 s. From 4:31 it would end at 4:44.2 and talk into the silence. From 4:30.5 it ends
   about 4:43.7, and the full silence runs 4:43.7–4:47.
3. **No 14 kHz high cut.** It dulls the whole film and is the kind of thing that makes a mix sound cheap. It is
   replaced by a -1.5 dB shelf above 10 kHz, which takes the edge off in a hall without losing air.
4. **Music under narration: about 8 dB of ducking, not 22–30 dB below.** At 22–30 dB below, the music vanishes on
   phones and laptops. Suggested: music and ambience peaks 12–18 dB under the voice while it speaks, 200 ms attack,
   800 ms release.
5. **Loudness:** this M&E bed is set to -25 LUFS so that, with narration at about -16 LUFS short-term, the full film
   lands near the bible's -16 LUFS integrated. Measure the final mix; don't add the numbers.
6. **No CRT whine in clip 13.** A 15.7 kHz tone is authentic but irritating in a hall and inaudible to many adults.
7. **One bird call (0:52) is a distant dove-like coo**, placed far and quiet; if it ever reads as fake on big
   speakers, drop it. Clip 4 works with wind alone.

## Timing notes for the editor

All times are absolute film time. The effects that follow picture (press cycle, telegraph, relay clicks, blips at
3:20.5 and 3:21.9, thread snap at 3:25.0, window ticks 4:24.4–4:29.7) are placed from the prompt descriptions. Once
the real clips exist, nudge the one-shots onto the frames where things actually happen, rather than moving the stems.

## Licences (keep this record with the project)

- **VSCO 2 Community Edition samples:** CC0 1.0 (public domain), by Versilian Studios. The Upright Piano was sampled by
  Simon Dalzell of Ivy Audio; redistribution is granted by Versilian Studios, and credit is encouraged but not required.
- **Effects, reverbs and pads:** generated for this project by the scripts in `audio/`.
- **Inter Display (animatic text):** SIL Open Font License 1.1.
- No sample from any film, documentary, broadcaster or known track is used.

## Pictures

All 20 clips are drawn by code (GLSL shaders in `visuals/glsl/`: a shared library, one file per clip, and a shared
grade), not by an AI video tool. Every frame is computed, so there is none of the morphing, flicker or extra
fingers AI video tends to show, and the look is one consistent material from the first frame to the last.

- **People** are built from anatomical parts (head about a quarter of seated height, sloped shoulders, tapering
  torso, jointed arms, hands with separate fingers and a thumb), blended into one outline, with hair and hide texture
  on the edges, breathing, rim light from the fire or screen, and light glowing through thin fingers. Heads are wrapped
  or turned away, so no outline carries facial features.
- **Period detail:** a mud-brick city with ziggurats (clip 7), a Sulawesi warty pig and a hand stencil (clip 6),
  cuneiform wedges (clip 8), a screw press with a pressman who pulls the bar and lays each sheet on the pile (clip 10),
  a 1960s machine room (clip 14). Clips 11 and 15 use real coastlines (Natural Earth, public domain).
- **Timed to the sound:** clay marks on a 1.05 s grid, the press cycle (thump, sheet onto the pile, creak), the two
  computer blips and the thread snapping, the windows lighting and going dark, the bells on the two panels.

Rendering: `visuals/render.js` draws a scene frame by frame in headless Chromium (for checks). The final clips were
rendered on Kaggle CPU notebooks with `kaggle/make_worker.py` (Mesa's llvmpipe OpenGL, about 15 times faster here),
then checked with `visuals/qa_clip.py` (every frame scanned for jumps and flicker) and by eye.
`visuals/finish.sh` composites the end screen, exports it with transparency, and `visuals/final.sh` assembles the film.

### Outputs (in `out/`)

| File | What it is |
|---|---|
| `film/project_p_film_v1_1080p24.mp4` | The film: 1920x1080, 24 fps, 5:00, H.264 High, 18 Mbps two-pass, music and effects at -18 LUFS (no narration) |
| `film/project_p_film_v1_1080p24_projector.mp4` | Same, blacks lifted ~5% for projectors that crush dark detail |
| `film/project_p_film_v1_720p_phone.mp4` | Phone preview |
| `project_p_end_screen_overlay_alpha.mov` | The mark, PROJECT P and COMING SOON alone, ProRes 4444 with alpha, for re-editing |
| `kaggle/clip_NN.mp4` | The 20 clips, picture only, CRF 12 |

### Visual decisions against the bible

1. **Silhouettes, faces:** profile figures are hooded or hair-covered so no face outline shows; the bible's rule holds.
2. **Clip 3** eases into the dive and out again instead of a constant push, so the long descent never lurches.
3. **Clip 5** ends close on the fire and the hands held to it. Code-drawn hands hold up close, so the bible's
   last frame is kept.
4. **Clip 10:** the pile of printed sheets sits on the end of the press bed, as on period presses.
5. **Clip 18 and 19** show the same building (same grid, roofline and windows), near and far, so the dissolve between
   them reads as one place.
6. **End screen:** the mark is centred on its visible shapes, not on its 48 x 56 drawing box (the box is 4.6 units
   taller than the shapes, which would push the mark 33 px high), and the tracking is balanced so PROJECT P and
   COMING SOON are truly centred. Measured: mark centre (959, 454), title (961, 824), subtitle (960, 892).
