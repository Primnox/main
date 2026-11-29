#!/usr/bin/env bash
# Assemble the 5:00 film from clip_01..clip_20 (video) and the full soundtrack.
# Each cut sits exactly on a multiple of 15 s: a 0.5 s dissolve is centred on the cut, made from
# 0.25 s freeze-frame handles (the last 2 s of every clip are almost still, so they don't show).
# Clip 19 -> 20 uses a 1 s dissolve. Fade to black over the last 0.5 s. All metadata stripped.
#   final.sh OUT_DIR
set -euo pipefail
OUT=$1
cd "$OUT"
inputs=(); filt=""
for n in $(seq 1 20); do
  nn=$(printf %02d "$n")
  inputs+=(-i "clip_$nn.mp4")
  pre=0.25; post=0.25
  [ "$n" = 1 ] && pre=0
  [ "$n" = 20 ] && { pre=0.5; post=0; }
  [ "$n" = 19 ] && post=0.5
  filt+="[$((n-1)):v]settb=AVTB,fps=24,tpad=start_mode=clone:start_duration=$pre:stop_mode=clone:stop_duration=$post,format=yuv420p[v$n];"
done
prev="v1"
for n in $(seq 2 20); do
  d=0.5; [ "$n" = 20 ] && d=1
  cut=$(( (n - 1) * 15 ))
  off=$(python3 -c "print($cut - $d/2)")
  filt+="[$prev][v$n]xfade=transition=fade:duration=$d:offset=$off[x$n];"
  prev="x$n"
done
filt+="[$prev]trim=duration=300,fade=t=out:st=299.5:d=0.5,setpts=PTS-STARTPTS[vout]"
# soundtrack: the full mix raised by one fixed gain to -19 LUFS (a version without narration). A fast limiter with
# latency compensation shaves only the few loudest transients (press thumps, the swell, the bells), so every
# balance and the dynamics stay exactly as mixed. One-pass loudnorm is not used: it compresses the quiet passages.
G=$(python3 -c "
import soundfile as sf, pyloudnorm as pyln
x, sr = sf.read('project_p_music_and_effects.wav'); print(round(-19.0 - pyln.Meter(sr).integrated_loudness(x), 2))")
ffmpeg -y -hide_banner -loglevel error -i project_p_music_and_effects.wav \
  -af "volume=${G}dB,alimiter=limit=0.75:attack=4:release=60:level=disabled:latency=1,afade=t=out:st=299.5:d=0.5" \
  -c:a pcm_s24le -ar 48000 film_audio.wav
VENC=(-c:v libx264 -preset slow -tune grain -profile:v high -pix_fmt yuv420p -b:v 18M -maxrate 22M -bufsize 36M
      -passlogfile x264film -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv)
ffmpeg -y -hide_banner -loglevel error "${inputs[@]}" -filter_complex "$filt" -map "[vout]" -an \
  "${VENC[@]}" -pass 1 -f mp4 /dev/null
ffmpeg -y -hide_banner -loglevel error "${inputs[@]}" -i film_audio.wav -filter_complex "$filt" \
  -map "[vout]" -map 20:a -c:a aac -b:a 320k -ar 48000 "${VENC[@]}" -pass 2 \
  -map_metadata -1 -map_chapters -1 -fflags +bitexact -movflags +faststart project_p_film_v1_1080p24.mp4
rm -f x264film*
# phone preview, and a projector version with the blacks lifted ~5% (projectors crush dark detail)
ffmpeg -y -hide_banner -loglevel error -i project_p_film_v1_1080p24.mp4 -vf scale=1280:720 -c:v libx264 -preset slow -b:v 6M \
  -c:a aac -b:a 192k -map_metadata -1 -movflags +faststart project_p_film_v1_720p_phone.mp4
ffmpeg -y -hide_banner -loglevel error -i project_p_film_v1_1080p24.mp4 -vf "lutyuv=y='val*0.95+11'" -c:v libx264 -preset slow \
  -tune grain -b:v 18M -c:a copy -map_metadata -1 -movflags +faststart project_p_film_v1_1080p24_projector.mp4
echo done
