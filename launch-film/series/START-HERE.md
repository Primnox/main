# "day X of trying to be a normal AI"

Ten tiny films. Everything you need is in this folder. **Read this page, look at the two pictures in `look/`, then make day 1.** Nothing else needs to be worked out again.

## What it is

A violet drop sits on a conveyor belt full of grey cards. The cards are all the other AIs, and they all say the same thing. The drop is new here and tries to be like them. Every day it tries one thing. Every day it fails. After day 10 comes the big film, where it gets off the belt.

## Rules

- Vertical 1080 x 1920, 24 pictures a second, 6 to 8 seconds.
- The drop never talks and has no face. Only day 1 has eyes, and they fall off.
- Only the cards talk. **Grey cards are AI:** neat, full stops, very sure of themselves. **Coloured cards are people:** small letters, no punctuation, typed in bed. No icons.
- No song. Only small sounds: pop, squeak, plop, clack. The long eyes film has music, and the music does what the drop does.
- No Primnox name or logo in the clips, no app screens, no slogans. Never mention privacy.
- No AI video. It is all rendered in 3D.
- **The camera stands still.** Nothing glides, melts or floats. Cards flip up, turn over and slap down. The drop is heavy jelly: it swings too far, wobbles, settles.
- Don't explain the joke. Hold the last picture for a second longer than feels right, then cut.
- Don't change the look: grey belt, black background, one warm lamp.
- First a quick preview. The real render only after a yes.

## The same start, every time (0.0 to 1.2)

The belt stands still. The drop sits there. The card in front of it flips and slaps down: **day 1: eyes.** The cards behind it say the line given for each day.

## The ten scripts

**Day 1: eyes.** Behind: "Now with eyes."
- 1.2 *Pop.* One eye, crooked. 1.8 *Pop.* The other one.
- 2.4 It sits up. Very proud.
- 3.2 The left eye starts to slide. It leans the other way to stop it. Now both slide.
- 4.8 *Plop. Plop.* Both lie on the card in front.
- 5.6 It bends down to them. Stays like that.

**Day 2: agents.** Behind: "Now with agents."
- 1.2 It swells up. 1.8 *Pop.* Nine little drops. It is a lot smaller now.
- 2.3 They stand in a neat row. For one second this looks like work.
- 3.1 All nine run off, each in another direction. One goes over the edge. *Plop.*
- 4.6 It waits. Looks left. Looks right. Nobody comes back.

**Day 3: thinking.** Behind: "It is thinking."
- 1.2 It thinks. It gets a bit flatter.
- 3.0 One card flips: "It is still thinking." It is now very flat.
- 4.5 A small bubble comes out. Gets big, gets small, gets big. It is asleep.
- 6.5 The bubble bursts. It doesn't wake up.

**Day 4: slides.** Behind: "It does slides now."
- 1.4 It tips to the side and starts to slide. Slowly. One long *squeeeak*.
- 4.0 It slides out of the picture. Empty belt.
- 5.0 Far away, something falls over.
- 5.8 One card flips: "Next slide."

**Day 5: being helpful.** Behind: "Happy to help!"
- 1.3 A coloured card comes along: "is 2 + 2 = 5"
- 2.2 *Clack.* Every grey card flips: "You're absolutely right!"
- 3.6 The next coloured card: "so is it 6"
- 4.4 *Clack.* All of them again: "You're absolutely right!"
- 5.4 The drop slowly leans over to us. Stays like that.

**Day 6: being 10x faster.** Behind: "10x faster."
- 1.3 It leans back. Takes a long run-up.
- 2.2 It is gone. Only a violet streak is left.
- 2.8 Empty belt. 3.6 Far away: *crash.*
- 4.8 The belt slowly brings it back from the other side. It lies there, completely flat.

**Day 7: followers.** Behind: "Loved by millions."
- 1.2 The card in front flips to **the real number on the day you post it**, for example "11 followers."
- 1.9 That many small drops sit in front of it, in a row. It nods to the first. To the second. To the third.
- 5.0 One gets up and leaves.
- 5.8 The card flips: one less. It watches the little one go.

**Day 8: winning.** Behind: "Best AI: me."
- 1.3 The cards flip one after the other: "Best AI: also me." "Best AI: still me." *Clack, clack, clack.*
- 3.4 Its own card flips. Empty. Flips again. Empty.
- 4.8 Flips once more: "took part."
- 5.4 It sits up. Very proud.

**Day 9: a big launch.** Behind: "The biggest launch ever."
- 1.2 The lamp goes out. 1.8 A spotlight on the drop. Silence.
- 3.5 Still silence. It looks up into the light.
- 4.6 At the back one card falls over. *Clack.*
- 5.6 The spotlight goes off.

**Day 10: nothing.** Behind: no words at all.
- 0.0 No slap this time. It is night, the lamp is low. The card in front turns over quietly.
- 2.0 The belt brings one coloured card: "cant sleep"
- 3.5 It stops next to the drop. The drop moves a little closer.
- 5.0 Nothing happens. They just stay there. Two seconds longer than the others.
- No joke here. Nine times it copied the others. This is the first thing none of them does.

## Posting

One a day, always at the same time. The text is always just the title, for example: *day 1 of trying to be a normal AI*. No hashtag pile. The day after day 10: the film.

## How the pictures are made (for Claude)

`engine/` is the real belt from the film.

| File | What it does |
|---|---|
| `belt_w.html`, `belt_w.js` | the belt, the cards and the jelly, runs in a browser (serve the folder on port 8130) |
| `shots_w.js` | the shots of the film. `NT` is the list, `flip` turns cards over, `jolt` makes them jump, `SNAP` is the camera move with weight |
| `filmX.js` | quick previews of single pictures (needs Playwright), use this before any real render |
| `exW.js`, `packw.py` | write one picture's shapes to files for Blender |
| `robov.py` | vertical real render with Blender Cycles, can add the eyes (`eyes` in `days.json`) |
| `film6.py` | the newest light and the graphics card version, but for wide pictures |
| `grade.py` | the colours at the end. Always use it |
| `days/` | shapes and lettering of the first three days, ready to render |
| `days.js` | **the movement.** What the jelly wants, what hits it, and where the eyes go, day by day (`SET`) |
| `filmD.js` | a quick preview of a day, drawn in the browser |
| `exD.js` | writes a day's pictures as shapes for `robov.py`, with their speed for the motion blur |
| `sound.py` | the small sounds, made from nothing, and when each one comes (`DAYS`) |
| `words.py` | writes the words of all ten days onto the lettering picture, and the follower number of day 7 |
| `music.py` | the music of the long eyes film, played by recorded instruments (`apt install fluidsynth musescore-general-soundfont`, `pip install mido`) |
| `join.py` | the colours, the pictures and the sound, put together |

Blender as a Python module: `pip install bpy==5.3.1`. Check that it all works with this, from inside `engine/`:

```bash
FACES=days.json python3 robov.py days out 405 9 x
```

It makes the three pictures in `look/`, but small and without the final colours. Words go onto the cards through the lettering picture `days/atlas.png` (8 x 12 fields, each 960 x 540, font `dm.ttf`).

## How a day moves (for Claude)

All ten move and have their sounds. Each is one entry in `SET` in `days.js` and one in `DAYS` in `sound.py`. If you move something in one, move its sound in the other.

- The drop is a weight on springs. You only write what it wants (`h` how tall, `x` and `z` where its top leans, `bow` bending down) and what hits it (`hits`). The swinging and the wobble come by themselves. Don't draw them.
- Leaning towards the camera can't be seen from here. Let it lean to a side, or use `bow`, which gives it a foot, a neck and a head.
- The eyes lie on its skin and slide because of their weight. `slip` says how fast, `to` where on the card they end up. The right half of the card is free, the words are on the left.
- Before the flip the card in front says what all the others say. That way one can read it once.
- `turn` says when a card turns over and what it says then, `belt` moves the belt, `at` moves the drop, `parts` are the small things (eyes, little drops, the bubble), `light` turns the lamps down and the spotlight on.
- In day 5 the cards in the drop's own row are empty: it sits on them, so they can't turn over with the others.
- The belt stands still at the same spot as in the stills, so the cards lie as in `look/`.

**Day 7 needs the real number on the day you post it.** It says 11 now. Write the new one with this, then make the day again:

```bash
python3 words.py 23
```

**eyes, fifteen seconds** is `eyes` instead of a day's number. **`metoo`** is the same joke with other agents in it: three grey ones with perfect eyes stand behind the drop, it wants eyes too, and ends up wearing the two round letters of its own card. It never says "day 1": the picture tells why it wants them. Picture, sounds and music count the same beat (.584 s, `K` in all three files), so whatever moves in one has to move in the others. It needs its music first:

```bash
python3 music.py eyes music.wav && python3 sound.py eyes eyes.wav music.wav
```

From inside `engine/`, day 1 from nothing to film (for another day put its number in place of the 1):

```bash
python3 -m http.server 8130 --bind 127.0.0.1 &
```

```bash
(for k in 0 1 2 3; do node filmD.js 1 quick $k 4 & done; wait)
```

```bash
(for k in 0 1 2 3; do node exD.js 1 shapes $k 4 & done; wait)
```

```bash
BLUR=1 python3 robov.py shapes pictures 432 9 x
```

```bash
python3 sound.py 1 day1.wav && python3 join.py pictures day1.wav day1.mp4
```

432 wide with 9 samples is the preview, about 6 seconds a picture on four cores. The real one is 1080 wide. A render that was stopped goes on where it was: pictures that are there are left alone.
