# strip-face

The memory strip (`labs/memory-strip`) built into the app as Primnox's face, on
2026-12-16, in two looks. Neither is in the app: the owner went back to the drop.

| Folder | Look | Where it ran |
|---|---|---|
| `hologram/` | The sketch's own threads, dust and glow, see-through | commit `154bb106` on `ui/polish` |
| `metal/` | A solid polished ribbon: thickness, brushed grain, studio lamps, a shadow, one line of light | commit `c5e12d7e` on `ui/polish` |

Both work: 40 moods tied to what a reply is really doing, a closed ring for a model on
this device, a time machine over the person's own chats, sounds, a still picture for
reduced motion, and the drop where WebGL is missing.

- `strip.ts` draws, `moods.ts` moves, `faceMood.ts` decides the mood, `engine.ts` runs it
  on one canvas that moves between screens, `FaceStage.tsx` is the full screen.
- Needs `three` 0.147.0. To try one again, copy its folder to `frontend/src/app/face/`;
  the commit above shows where it was hooked in (Home, beside replies, both sign-ins,
  empty screens, Settings › Appearance).
- `pictures/` has both, in dark and light.
