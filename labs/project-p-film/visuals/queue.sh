#!/usr/bin/env bash
# Render a list of scenes one after another, encoding each with its slice of the soundtrack.
#   queue.sh OUT_DIR scene [scene ...]
set -u
OUT=$1; shift
cd "$(dirname "$0")"
for n in "$@"; do
  nn=$(printf %02d "$n")
  [ -f "$OUT/clip_$nn.mp4" ] && { echo "skip $nn (done)"; continue; }
  echo "start $nn $(date -u +%H:%M)"
  node render.js "$n" "$OUT/frames/clip$nn" all > "$OUT/frames.clip$nn.log" 2>&1 || { echo "FAILED $nn"; continue; }
  start=$(( (n - 1) * 15 ))
  ffmpeg -y -hide_banner -loglevel error -framerate 24 -i "$OUT/frames/clip$nn/f_%04d.png" \
    -ss "$start" -t 15 -i "$OUT/project_p_music_and_effects.wav" \
    -c:v libx264 -preset slow -crf 14 -tune grain -profile:v high -pix_fmt yuv420p \
    -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
    -c:a aac -b:a 320k -ar 48000 -shortest -map_metadata -1 -movflags +faststart "$OUT/clip_$nn.mp4" \
    && echo "done $nn $(date -u +%H:%M)" || echo "FAILED encode $nn"
done
