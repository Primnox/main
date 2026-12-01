# Project P film: handoff (2026-12-01)

Everything is on branch `ccr-c153fb27-gpn1sx` in `labs/project-p-film/`. Rendered media (`out/`) is NOT in git: re-create it with the commands below.

## What the user chose (their rules)
- Build on the **first code-drawn animated film** (GLSL shader scenes in `visuals/glsl/`, 20 scenes x 15 s = 5:00). It "made sense".
- **Dark** colour scheme everywhere: the world has slid into darkness; Project P at the end is the light. Humans are **dark silhouettes** (no detail).
- **Fly-in transitions** (like the Varanasi teaser): the camera dives into each scene's light at the end, the next scene grows out of its light.
- **Fluid/ink effect**: almost none during the film; **mandatory for the logo** at the end (scene 20).
- **Music**: dark *epic* orchestral (`audio/epic.py`). No bells, no airy hiss, **no long held horn melody** (user hated the "kuuu-kaaa-gaaa"); short brass stabs replace it. User approved the current version ("noice").
- **Voice**: robotic machine voice is OK (`audio/robot_mix.py`). Script = old 5-min script minus the cave-pig line (scene 6 is now a silent night journey).
- Keep replies to the user **very short and simple**; they get overwhelmed. Check every clip before showing it.
- Never use a second Kaggle account for more GPU quota. Don't use 3D models or outside reference images for drawn scenes.

## Done
- `audio/epic.py`: the dark epic score (96 BPM, 6 bars per 15 s scene, Am-F-Dm-E, cello/bass ostinato, low brass hammering, brass stabs, timpani, one silent bar 205-211 s before "Lo.", drop 240-270 s, final chord at 287 s).
  Render: `VSCO_DIR=<VSCO-2-CE> python3 audio/epic.py out` then master:
  `ffmpeg -i out/epic/epic_music.wav -af "volume=3.8dB,alimiter=limit=0.89:attack=2:release=60:level=disabled:latency=1" -ar 48000 -c:a pcm_s24le out/epic/epic_music_master.wav`
  Samples: `git clone --depth 1 https://github.com/sgossner/VSCO-2-CE` (CC0, 5.2 GB).
- `audio/narrate_tts.py`: Kokoro TTS (voice am_michael) narration, 19 lines -> `out/narration_v3/` (needs a Python 3.12 venv with `kokoro`, plus `espeak-ng`).
- `audio/robot_mix.py`: vocoder "machine" voice + music ducking -> `out/epic/film_audio_robot.wav`.
- Visuals changed: `glsl/lib.glsl` (ink x0.12 except scene 20), `glsl/main.glsl` + `scenes.html` (uniforms uZoom/uFocus/uFlash for fly-ins), new `glsl/scene06.glsl` (night journey).
- `kaggle/make_worker.py`: Kaggle CPU worker (moderngl/llvmpipe, about 15x faster than local Chromium). Finds each scene's brightest light in its first/last frame and zooms in/out of it (ZMAX 16 over 1.3 s, flash at the hand-over).

## Still to do
1. **Render the 20 clips on Kaggle CPU**: kernels `anikethpani/project-p-render-1..4` (scenes 1-5, 6-10, 11-15, 16-20). Worker 1 v4 was pushed and running at 06:20 UTC. Workers 2-4 were refused ("Maximum batch CPU session count of 5 reached"; 4 old v3 workers were still running). Push them again:
   `curl -X POST https://www.kaggle.com/api/v1/kernels/push -H 'Content-Type: application/json' --data @kaggle/worker_N_push.json`
   Then download `clip_NN.mp4` (`kernels/output?userName=anikethpani&kernelSlug=project-p-render-N`).
2. **Check every clip**: frame scan plus contact sheet. Do the fly-ins land on the light? Does anything flicker? Are humans dark? Is the scene too bright (darken if needed)?
3. **Assemble**: 20 clips in order, 0.4 s dissolve at each hand-over (at the zoom peak), soundtrack `out/epic/film_audio_robot.wav`, master to -16 LUFS with alimiter, 1080p plus a 720p phone copy. The old `visuals/assemble.sh` and `final.sh` show the encode settings.
4. Optional: the user may still want script changes; the end screen is `visuals/endscreen.*` (fluid logo).

## Other running/leftover jobs
- Kaggle GPU `project-p-video-5a` (anime clips, an old direction) runs until about 12:00 UTC. Not needed.
- Experiments that were rejected and should not be resumed: `textfilm/` (3D/ASCII/typography), the anime Wan teaser (`out/teaser/`), the real-footage cut (`out/realcut/`).
