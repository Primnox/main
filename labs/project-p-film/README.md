# Project P film: music and sound

Everything except the narration, for the 5:00 film: music, ambience, effects and the two end bells,
built to the cue sheet in the production bible.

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
