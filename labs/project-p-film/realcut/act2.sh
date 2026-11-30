#!/usr/bin/env bash
# Act 2 (scenes 4-19, 0:45-4:45) from real stock and archival footage, plus assembly of the full real-footage film.
# No camera moves are added. Each shot plays at its own speed: 25 fps sources are conformed to 24 by playing every
# frame 4% slower (as in act1.sh); 23.976/29.97/30/60 fps sources go through fps=24. 4:3 archival is scaled to
# 1440x1080 and pillarboxed to 1920x1080, never stretched or cropped. Same GRADE as act1.sh on everything.
#   act2.sh [PROJECT_DIR]
set -euo pipefail
P=${1:-/home/user/main/labs/project-p-film}
ST=$P/out/footage/stock; AR=$P/out/footage/archive; O=$P/out/realcut
mkdir -p "$O"
GRADE="eq=saturation=0.62:gamma=1.0,colorbalance=rs=-0.04:gs=-0.05:bs=0.07:rm=-0.02:gm=-0.03:bm=0.04:rh=0.0:gh=-0.01:bh=0.02,noise=alls=5:allf=t,vignette=PI/5"

# scene NAME shot...   shot = "kind|speed|file|in_seconds|frames"   kind: hd | sd ; speed: 24 (fps=24) | 25 (PAL conform)
scene() {
  local name=$1; shift
  local args=() fc="" n=0 total=0
  for s in "$@"; do
    IFS='|' read -r kind speed file in frames <<<"$s"
    local conform="fps=24"; [ "$speed" = 25 ] && conform="setpts=PTS*25/24,fps=24"
    local scale="scale=1920:1080:flags=lanczos"
    [ "$kind" = sd ] && scale="scale=1440:1080:flags=lanczos,pad=1920:1080:240:0:black"
    args+=(-ss "$in" -i "$file")
    fc+="[$n:v]$conform,$scale,setsar=1,trim=end_frame=$frames,setpts=PTS-STARTPTS[v$n];"
    total=$((total+frames)); n=$((n+1))
  done
  [ "$total" -eq 360 ] || { echo "scene $name has $total frames" >&2; exit 1; }
  local cat=""; for ((i=0;i<n;i++)); do cat+="[v$i]"; done
  ffmpeg -y -hide_banner -loglevel error "${args[@]}" -filter_complex "${fc}${cat}concat=n=$n:v=1:a=0,$GRADE,format=yuv420p[out]" \
    -map "[out]" -an -r 24 -frames:v 360 -c:v libx264 -preset slow -crf 14 -tune grain "$O/$name.mp4"
  echo "$name ok"
}

scene s04 "hd|24|$ST/4_mixkit_3880.mp4|0|360"   # dry savanna at evening, the drone's own drift back; nothing modern in frame
scene s05 "hd|24|$ST/5_mixkit_513.mp4|3.0|156" "hd|24|$ST/5_coverr_warming-up-by-the-fire-lltaht34d2.mp4|0|204"
scene s06 "sd|24|$AR/how_man_made_day__how_man_made_day.mp4|53.0|79" "sd|24|$AR/TwentySi1947__TwentySi1947.mp4|159.0|281"
scene s07 "sd|24|$AR/PlowThatBrokethePlains1__PlowThatBrokethePlains1.mp4|547.0|108" "hd|24|$ST/7_mixkit_2120.mp4|12.0|252"   # sprout in the furrow, then misty fields at sunrise (no modern road)
scene s08 "sd|24|$AR/TwentySi1947__TwentySi1947.mp4|259.0|360"
scene s09 "sd|24|$AR/how_man_made_day__how_man_made_day.mp4|60.0|360"
C=$AR/0868_Colonial_Living_Life_in_a_Colonial_Home_08_16_26_00__0868_Colonial_Living_Life_in_a_Colonial_Home_08_16_26_00.mp4
scene s10 "sd|24|$C|483.5|192" "sd|24|$C|850.2|168"
scene s11 "hd|24|$ST/11_mixkit_50729.mp4|0|168" "sd|24|$AR/Bookbind1961__Bookbind1961.mp4|318.5|192"   # worn old spines, then hands binding books (no modern library)
T=$AR/Telephon1946__Telephon1946.mp4
scene s12 "sd|24|$T|108.8|120" "sd|24|$T|309.25|59" "sd|24|$T|311.95|65" "sd|24|$T|408.8|50" "sd|24|$T|549.55|66"
TT=$AR/tomorrow_television__tomorrow_television.mp4
scene s13 "sd|24|$TT|306.3|89" "sd|24|$TT|313.7|77" "sd|24|$TT|188.3|82" "sd|24|$AR/RCAPrese1939__RCAPrese1939.mp4|101.8|112"
G=$AR/OnGuard1956__OnGuard1956.mp4
scene s14 "sd|24|$G|253.3|168" "sd|24|$G|269.5|72" "sd|24|$G|330.0|120"
E=$AR/Time-lapseAstronautPhotographyOfEarthfebruary32012__120210_EarthObs
scene s15 "hd|24|${E}_05.mov|0.5|216" "hd|24|${E}_02.mov|7.0|144"
TV=$AR/The_Story_of_Television__The_Story_of_Television_BW_inout.mp4
scene s16 "hd|24|$ST/16_coverr_students-walking-and-texting-on-camp.mp4|1.5|173" "hd|24|$ST/16_coverr_texting-on-the-train-ht1up4h1uf.mp4|0|187"   # today: phones, ending in a dark train lit by a screen
scene s17 "hd|24|$ST/17_mixkit_50737.mp4|0|360"
scene s18 "hd|25|$ST/18_coverr_manhattan-skyline-yfgcmbawdk.mp4|0|360"
scene s19 "hd|24|$ST/19_coverr_houston-texas-at-night-cv0v0bel04.mp4|0|144" "hd|24|$ST/19_mixkit_21573.mp4|1.5|216"

# assemble: act 1 + scenes 4-19 + end screen
{ echo "file '$O/act1_video.mp4'"; for i in $(seq -w 4 19); do echo "file '$O/s$i.mp4'"; done; echo "file '$P/out/film/clip_20.mp4'"; } > "$O/list_full.txt"
ffmpeg -y -hide_banner -loglevel error -f concat -safe 0 -i "$O/list_full.txt" -c copy "$O/film_real_video.mp4"
ffmpeg -y -hide_banner -loglevel error -i "$O/film_real_video.mp4" -i "$P/out/film/film_audio.wav" -map 0:v -map 1:a \
  -c:v copy -c:a aac -b:a 320k -shortest -map_metadata -1 -movflags +faststart "$O/film_real.mp4"
echo done
