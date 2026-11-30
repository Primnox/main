#!/usr/bin/env bash
# Act 1 (0:00-0:45) from real ESA/Hubble and NASA footage, cut to ACT1_SELECTS.md.
# No camera moves are added: each shot plays with its own motion. 25 fps shots are conformed to 24 fps
# by playing every frame 4% slower (the standard PAL-to-film method); the 59.94 fps ISS shots drop to 24.
#   act1.sh FOOTAGE_DIR OUT_DIR SOUNDTRACK.wav
set -euo pipefail
F=$1; O=$2; MIX=$3
mkdir -p "$O"
# one grade for all real footage: keep the real colour, desaturate a little, cool lavender shadows,
# pale lilac highlights, fine grain, light vignette
GRADE="eq=saturation=0.62:gamma=1.0,colorbalance=rs=-0.04:gs=-0.05:bs=0.07:rm=-0.02:gm=-0.03:bm=0.04:rh=0.0:gh=-0.01:bh=0.02,noise=alls=5:allf=t,vignette=PI/5"
seg() { # file in seconds_of_output out speed_factor extra_filter name
  local src=$1 in=$2 dur=$3 conform=$4 extra=$5 name=$6
  ffmpeg -y -hide_banner -loglevel error -ss "$in" -i "$F/$src" -an \
    -vf "$conform,scale=1920:1080:flags=lanczos,$extra${extra:+,}$GRADE,format=yuv420p" \
    -t "$dur" -r 24 -c:v libx264 -preset slow -crf 12 -tune grain "$O/$name.mp4"
}
# 15 s of output = 14.4 s of 25 fps source played at 24 fps
seg heic0714g.mp4 20.0 15 "setpts=PTS*25/24,fps=24" "eq=gamma=1.35:brightness=0.015,fade=t=in:st=0:d=3.0" a_deepfield
seg heic1705a.mp4 28.8 15 "setpts=PTS*25/24,fps=24" "" b_orion
seg nasa_iss_earth_views.mp4 49.4 7 "fps=24" "" c_limb
seg nasa_iss_earth_views.mp4 59.8 8 "fps=24" "" d_ocean
printf "file '%s'\n" a_deepfield.mp4 b_orion.mp4 c_limb.mp4 d_ocean.mp4 > "$O/list.txt"
ffmpeg -y -hide_banner -loglevel error -f concat -safe 0 -i "$O/list.txt" -c copy "$O/act1_video.mp4"
ffmpeg -y -hide_banner -loglevel error -i "$O/act1_video.mp4" -t 45 -i "$MIX" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k \
  -shortest -map_metadata -1 -movflags +faststart "$O/act1_preview.mp4"
echo done
