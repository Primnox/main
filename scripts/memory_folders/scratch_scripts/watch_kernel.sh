#!/usr/bin/env bash
# watch_kernel.sh <kernel> <outdir> [max_minutes] [file_pattern]: poll a Kaggle kernel every 5 min; fetch its
# output when it stops running. A lost login (403 / denied) is waited out, not taken as the end.
K="$1"; OUTD="$2"; MAX="${3:-600}"; PAT="${4:-}"
export PYTHONUTF8=1
for i in $(seq 1 $((MAX / 5))); do
  S=$(python -m kaggle kernels status "$K" 2>&1)
  echo "$(date +%H:%M) $S" | tail -n 1
  case "$S" in
    *RUNNING*|*QUEUED*|*denied*|*403*|*Forbidden*|*Unauthorized*|*401*) sleep 300 ;;
    *)
      mkdir -p "$OUTD"
      if [ -n "$PAT" ]; then python -m kaggle kernels output "$K" -p "$OUTD" --file-pattern "$PAT" 2>&1 | tail -n 3
      else python -m kaggle kernels output "$K" -p "$OUTD" 2>&1 | tail -n 3; fi
      ls -la "$OUTD"; exit 0 ;;
  esac
done
echo "gave up waiting"
