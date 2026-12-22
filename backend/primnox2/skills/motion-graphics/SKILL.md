---
name: motion-graphics
description: fast-cut videos with music, cut on the beat, that play in the panel and save as MP4
title: Motion graphics
example: Make a launch video for my app
triggers: motion graphics, motion graphic, make a video, make me a video, create a video, generate a video, a video about, a video of, video explaining, video that shows, explainer video, launch video, promo video, trailer, reel, brag, animated explainer, animate this, animate it, animate how, animated video, an animation, animation of, animation that, animation showing, animation explaining, video with music, video with sound, mp4 with music, mp4 with sound, as an mp4, an mp4, mp4 file, video file, save it as an mp4
---

A video is a page that uses Primnox's **motion kit**: you write the scenes, the kit
draws them, cuts between them on the beat of its own music, plays the result in the
panel beside the chat, and its **Save video** button saves an MP4. Make it with
`artifact_create`, kind `html`:

    <tool name="artifact_create">{"kind": "html", "title": "Primnox launch", "content": "<!doctype html>…"}</tool>

The whole page:

```html
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Primnox launch</title>
<script src="https://primnox.tech/kit/motion.js"></script></head><body><script>
Motion.film({
  title: 'Primnox launch', bpm: 124, format: 'landscape',
  scenes: [
    { type: 'hook', beats: 4, kicker: 'Primnox', text: 'Your AI. On your PC.' },
    { type: 'words', beats: 4, words: ['Chat.', 'Code.', 'Create.', 'Remember.'] },
    { type: 'chat', beats: 8, caption: 'Ask with any model', messages: [
      { from: 'you', text: 'Make me a pitch deck for a coffee subscription' },
      { from: 'ai', text: 'Done: 9 slides in your workspace. Want a darker cover?' } ] },
    { type: 'code', beats: 8, title: 'Code · my-app', caption: 'An agent in your projects', lines: [
      '> fix the failing test', '- if (sum > 100)', '+ if (sum >= 100)', '> npm test', '✓ 12 passed' ] },
    { type: 'list', beats: 6, title: 'A workspace beside the chat', items: ['Documents', 'Sheets', 'Decks', 'Apps'] },
    { type: 'stat', beats: 4, kicker: 'Caching', value: '94%', label: 'of the prompt read from cache' },
    { type: 'words', beats: 4, inverse: true, words: ['Local', 'first.'] },
    { type: 'logo', beats: 8, name: 'Primnox', line: 'Your models. Your files. Your computer.', url: 'primnox.tech' },
  ],
});
</script></body></html>
```

Then say in one or two lines what it shows, that it plays in the panel, and that
**Save video** makes the MP4 (it plays through once while it records, sound included).

## The scene types

That block shows every field the kit takes; **never open or search the kit's source.**

| type | fields | use it for |
|---|---|---|
| `hook` / `title` | `text`, `kicker`, `sub` | the first 2 seconds; a big line that rises word by word |
| `words` | `words` (2 to 6), `caption`, `flip` | rhythm: one word or short phrase per cut, colours flipping |
| `chat` | `messages` [{`from`: 'you' or 'ai', `text`}], `caption`, `app` | the product in use: you type, the reply streams in |
| `code` | `lines`, `title`, `caption` | a terminal: `> ` lines type themselves, `+`/`-` lines are a diff, `✓` lines are green |
| `list` | `title`, `items` (3 to 6) | features landing one per half beat |
| `cards` | `title`, `items` [{`title`, `text`}] (2 to 4) | a few things side by side |
| `stat` | `value` ('94%', '$0.0005', '1,048,576'), `label`, `kicker` | a number that counts up and hits |
| `split` | `left`, `right`: {`label`, `title`, `text`} | before and after, them and us |
| `logo` / `outro` | `name`, `line`, `url` | the end card |

Every scene takes `beats` (its length: 2 beats is a fast cut, 8 a long hold),
`cut` (how it comes in: `punch`, `whip`, `flash`, `wipe`, `zoom` or `cut`; leave
it out and the kit varies them), `inverse: true` (accent background, dark text)
and `push` (the slow camera push, default 0.04; 0 for none). A scene with more in it than its
beats can show (a long `chat`, many `lines`) runs on until it has shown it.

Film fields: `bpm` (110 to 128 for punchy, 90 to 100 for calm), `format`
(`landscape` 1920x1080, `vertical` 1080x1920 for Reels and Shorts, `square`),
`colors` ({`accent`, `bg`, `fg`} as hex, from the product's own palette when there
is one), `music` (below), `sfx: false` for no effects, `cuts` (the list it varies).

## Fast cuts: how to edit it

- **Short.** 15 to 25 seconds, 18 to 22 is the sweet spot. At 124 bpm a beat is
  about half a second, so 40 beats is 20 seconds.
- **The hook is everything.** The first 2 seconds (4 beats) decide whether anyone
  keeps watching. Plan it first: the boldest true claim, in under eight words.
- **Shape:** hook (4 beats) → reveal (4 to 8) → two or three highlights (4 to 8 each)
  → punchline and end card (6 to 8). A starting shape, not a rule.
- **Cut on the beat, never hold still.** Mostly 4-beat scenes, a `words` scene or two
  for rhythm, an 8-beat hold only where something must be read or watched.
- **Show the thing.** Use `chat` and `code` with the product's real flow (what you
  ask, what it does, the result) rather than describing it. Small illustrative
  text is fine; invented numbers, quotes or customers are not.
- **Readable.** A line meant to be read stays on screen about 0.3 s per word after
  it has fully landed: a 6-word `hook` needs 4 beats at 124 bpm, not 2.
- **Specific.** Its own words and claims, never "streamline your workflow".
- **Clear to a stranger.** After one viewing, someone who has never heard of it
  knows what it does, who it is for and where to get it (the `logo` scene's `url`).
- **Vertical** (`format: 'vertical'`) for Reels, TikTok and Shorts: the kit keeps
  text clear of the platform's buttons.
- People's data on screen is always made up ("Ani", "ani@example.com"), never real.

## Sound

Music and effects are made by the kit on the same beat grid as the cuts, so every
cut lands on a beat and gets its own hit or whoosh. The default is a driving
four-chord loop. To change it:

    music: { sections: [ { bars: 2, chords: ['Am7', 'Fmaj7'], beat: 'none' },
                         { bars: 8, chords: ['Am7', 'Fmaj7', 'C', 'G'], beat: 'drive' } ] }

`beat`: `'none'`, `'soft'`, `'half'` or `'drive'`. Chords: majors, `m`, `7`, `maj7`,
`sus2`, `sus4`. `music: null` for silence. Extra effects on a moment:
`cues: [{ at: 3.2, sound: 'chime' }]` (pop, tick, chime, whoosh, rise, hit,
success, type). Browsers start sound after a click in the page: the play bar's
speaker button. Say so in a few words.

## Something the types don't cover

Give a scene `draw(t, dur, M)` instead of a type: it paints one frame `t` seconds
into the scene, the same picture for the same `t` (no state between frames, no
timers, no `Math.random()` at draw time). `M` is the kit: `M.W`, `M.H`, `M.C`
(palette: bg, fg, muted, accent, accent2, panel, good, bad), `M.ctx` (the canvas),
`M.text(s, x, y, {size, weight, color, align, alpha, maxW})`,
`M.reveal(lines, x, y, size, t, start)`, `M.fit(s, maxW, maxSize, maxLines)` →
{size, lines}, `M.box(x, y, w, h, r, {fill, stroke})`, `M.dot`, `M.ring`, `M.glow`,
`M.cursor(x, y, press)`, `M.windowFrame(x, y, w, h, title)`, and the easings
`M.appear(t, start, len)`, `M.expo`, `M.back`, `M.spring`, `M.easeInOut`, `M.lerp`,
`M.pulse()` (1 on each beat). Use it for one scene, not the whole film.

## Changing it

`artifact_update` with its id: edit only the scenes that change ("make the hook
shorter", "vertical for Reels", "calmer music"). Never retype the page.

Credits: the creative rules follow /brag by latent-spaces (MIT), see NOTICE.md.
