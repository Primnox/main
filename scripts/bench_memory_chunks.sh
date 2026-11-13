#!/usr/bin/env bash
# Run bench_memory_blind.py one scenario at a time, skipping scenarios already scored, so a run
# that is killed (worker restart, rate limits) resumes where it stopped.
# usage: bench_memory_chunks.sh OUT_DIR TAG DATA_DIR SPLIT N_SCENARIOS [bench args...]
set -u
out=$1; tag=$2; data=$3; split=$4; n=$5; shift 5
mkdir -p "$out"
for i in $(seq 0 $((n - 1))); do
  f="$out/${tag}_$(printf %02d "$i").json"
  [ -s "$f" ] && continue
  python "$(dirname "$0")/bench_memory_blind.py" --split "$split" --data "$data" --only "$i" --json "$f" "$@" \
    > "$out/${tag}_$(printf %02d "$i").txt" 2>&1 || rm -f "$f"
done
