#!/usr/bin/env bash
# Encode rendered frames to clips with their slice of the soundtrack.
#   assemble.sh OUT_DIR
set -euo pipefail
OUT=${1:-out}
MIX="$OUT/project_p_music_and_effects.wav"
enc() {  # frames_dir audio_start out_file
  ffmpeg -y -hide_banner -loglevel error -framerate 24 -i "$1/f_%04d.png" \
    -ss "$2" -t 15 -i "$MIX" \
    -c:v libx264 -preset slow -crf 14 -tune grain -profile:v high -pix_fmt yuv420p \
    -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
    -c:a aac -b:a 320k -ar 48000 -shortest -map_metadata -1 -movflags +faststart "$3"
}
enc "$OUT/frames/clip01" 0 "$OUT/clip_01.mp4"
enc "$OUT/frames/clip05" 60 "$OUT/clip_05.mp4"
# test reel: both clips, 0.5 s dissolve between them, audio crossfaded the same way
ffmpeg -y -hide_banner -loglevel error -i "$OUT/clip_01.mp4" -i "$OUT/clip_05.mp4" \
  -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=14.5,format=yuv420p[v];[0:a][1:a]acrossfade=d=0.5[a]" \
  -map "[v]" -map "[a]" -c:v libx264 -preset slow -crf 16 -tune grain -c:a aac -b:a 320k -map_metadata -1 \
  -movflags +faststart "$OUT/project_p_test_clips_01_05.mp4"
echo done
