#!/usr/bin/env bash
# Final master of the real-footage film: soft highlight roll-off (whites ease to about 93% instead of clipping),
# two-pass H.264 at 18 Mbps with Rec.709 tags, the film soundtrack, metadata stripped; plus a copy small enough to share.
#   master.sh PROJECT_DIR
set -euo pipefail
P=$1; O=$P/out/realcut
VF="curves=all='0/0 0.8/0.79 1/0.93',format=yuv420p"
ENC=(-c:v libx264 -preset slow -tune grain -profile:v high -b:v 18M -maxrate 22M -bufsize 36M -passlogfile "$O/x264real"
     -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv)
ffmpeg -y -hide_banner -loglevel error -i "$O/film_real_video.mp4" -vf "$VF" -an "${ENC[@]}" -pass 1 -f mp4 /dev/null
ffmpeg -y -hide_banner -loglevel error -i "$O/film_real_video.mp4" -i "$P/out/film/film_audio.wav" -vf "$VF" -map 0:v -map 1:a \
  "${ENC[@]}" -pass 2 -c:a aac -b:a 320k -ar 48000 -map_metadata -1 -map_chapters -1 -fflags +bitexact -movflags +faststart \
  "$O/project_p_film_real_v1_1080p24.mp4"
ffmpeg -y -hide_banner -loglevel error -i "$O/project_p_film_real_v1_1080p24.mp4" -c:v libx264 -preset slow -tune grain -b:v 9M \
  -maxrate 12M -bufsize 18M -c:a copy -map_metadata -1 -movflags +faststart "$O/project_p_film_real_v1_share.mp4"
rm -f "$O"/x264real*
echo master done
