#!/usr/bin/env bash
# auto_resume.sh: wait for Kaggle auth and agy credits to come back (the user logs in / swaps accounts),
# then continue round 10 without anyone at the keyboard. Polls every 10 min for up to MAX_H hours.
#   Kaggle back -> create the primnox-identity-rows dataset, push primnox-r10a, fetch the Hindsight output
#   agy back    -> finish the who-is-who training people, audits and votes; the blind set; duo leftovers
W="$(cd "$(dirname "$0")" && pwd)"
export PYTHONUTF8=1
MAX_H="${1:-10}"; MODE="${2:-both}"
KAGGLE_DONE=0; AGY_DONE=0; [ "$MODE" = agy ] && KAGGLE_DONE=1; [ "$MODE" = kaggle ] && AGY_DONE=1
log() { echo "$(date +%H:%M) $*" | tee -a "$W/auto_resume.log"; }
for i in $(seq 1 $((MAX_H * 6))); do
  if [ $KAGGLE_DONE = 0 ] && python -m kaggle kernels status anikethpani/primnox-hindsight-bench > "$W/hs_status.txt" 2>&1; then
    log "kaggle: auth works; $(cat "$W/hs_status.txt")"
    python -m kaggle datasets create -p "$W/kaggle_identity_ds" 2>&1 | tail -n 2 | tee -a "$W/auto_resume.log"
    sleep 240
    python -m kaggle kernels push -p "$W/kaggle/primnox-r10a" 2>&1 | tail -n 2 | tee -a "$W/auto_resume.log"
    if grep -qvE "RUNNING|QUEUED" "$W/hs_status.txt"; then
      mkdir -p "$W/hs_out4"; python -m kaggle kernels output anikethpani/primnox-hindsight-bench -p "$W/hs_out4" 2>&1 | tail -n 2
      [ -f "$W/hs_out4/hs_bench_results.json" ] && python "$W/agy/hs_score.py" "$W/hs_out4/hs_bench_results.json" | tee -a "$W/auto_resume.log"
    fi
    KAGGLE_DONE=1
  fi
  if [ $AGY_DONE = 0 ] && (cd "$W/agy" && python -c "import drive, pathlib; drive.agy('Reply OK.', 'gemini-3.8-flash-low', pathlib.Path('ping_resume'))" > /dev/null 2>&1); then
    log "agy: credits back; running the identity and duo chains"
    cd "$W/agy"
    # audits first: 32 training people are already written and quota windows are short
    for r in 1 2; do python identity.py audit train >> identity_resume.log 2>&1; done
    python identity.py vote train >> identity_resume.log 2>&1
    python duo.py audit >> identity_resume.log 2>&1
    python identity.py audit blind >> identity_resume.log 2>&1
    for r in 1 2; do python identity.py write blind >> identity_resume.log 2>&1; done
    python identity.py audit blind >> identity_resume.log 2>&1
    python identity.py write train >> identity_resume.log 2>&1
    python identity.py audit train >> identity_resume.log 2>&1
    python identity.py write open >> identity_resume.log 2>&1
    python identity.py audit open >> identity_resume.log 2>&1
    for s in pilot train blind open; do python identity.py vote $s >> identity_resume.log 2>&1; done
    python duo.py vote >> identity_resume.log 2>&1
    grep -E "^(pilot|train|blind|open|duo):|  (kind|about|folder) " identity_resume.log | tail -n 20 | tee -a "$W/auto_resume.log"
    NV=$(ls identity/train/p*/voted.json 2>/dev/null | wc -l)
    cd "$W"
    log "agy chain pass done: $NV training people voted"
    [ "$NV" -ge 30 ] && AGY_DONE=1
  fi
  if [ $KAGGLE_DONE = 1 ] && [ $AGY_DONE = 1 ]; then log "both done"; exit 0; fi
  sleep 600
done
log "stopped after $MAX_H h: kaggle done=$KAGGLE_DONE agy done=$AGY_DONE"
