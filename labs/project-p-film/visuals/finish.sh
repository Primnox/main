#!/usr/bin/env bash
# After the final Kaggle render: composite the end screen onto clip 20, export the overlay
# with transparency for the editor, stage all 20 clips and assemble the film.
#   finish.sh OUT_DIR  (expects OUT_DIR/kaggle/clip_01..20.mp4 and the soundtrack WAV)
set -euo pipefail
OUT=$(cd "$1" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
FILM="$OUT/film"
mkdir -p "$FILM"
# clip 20: background frames -> end screen composite (and alpha overlay) -> video
rm -rf "$OUT/end/bg" "$OUT/end/comp" "$OUT/end/alpha"; mkdir -p "$OUT/end/bg"
ffmpeg -y -hide_banner -loglevel error -i "$OUT/kaggle/clip_20.mp4" -start_number 0 "$OUT/end/bg/f_%04d.png"
node "$HERE/endscreen.js" "$OUT/end/bg" "$OUT/end/comp" "$OUT/end/alpha"
ffmpeg -y -hide_banner -loglevel error -framerate 24 -i "$OUT/end/comp/f_%04d.png" -c:v libx264 -preset slow -crf 12 -tune grain \
  -profile:v high -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -map_metadata -1 "$FILM/clip_20.mp4"
ffmpeg -y -hide_banner -loglevel error -framerate 24 -i "$OUT/end/alpha/f_%04d.png" -c:v prores_ks -profile:v 4444 -pix_fmt yuva444p10le \
  -map_metadata -1 "$OUT/project_p_end_screen_overlay_alpha.mov"
for n in $(seq 1 19); do nn=$(printf %02d "$n"); ln -sf "$OUT/kaggle/clip_$nn.mp4" "$FILM/clip_$nn.mp4"; done
ln -sf "$OUT/project_p_music_and_effects.wav" "$FILM/project_p_music_and_effects.wav"
bash "$HERE/final.sh" "$FILM"
