#!/bin/bash
# What the training machine does, from its first minute to its last. Started by the door (../door.yaml); what lands in
# $KEEP is copied to the private folder while it runs, so a machine that is stopped halfway leaves what it had.
#
#   BASE       the open model to start from           ROUNDS, RATE, RANK, ROOM   see train.py
#   HOURS      stop learning after this long          ONLY=exam                  no training: how good is BASE?
set -uo pipefail
CODE=${CODE:-/opt/ml/input/data/code}
KEEP=${KEEP:-/opt/ml/checkpoints}
WORK=${WORK:-/opt/ml/work}
BASE=${BASE:-google/gemma-4-E2B-it}
mkdir -p "$KEEP" "$WORK"
cd "$WORK" || exit 1
export HF_HOME=$WORK/hf HF_HUB_ENABLE_HF_TRANSFER=0 TOKENIZERS_PARALLELISM=false PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
exec > >(tee -a "$KEEP/log.txt") 2>&1
step() { echo; echo "=== $(date -u +%H:%M:%S) $*"; }
fail() { echo "FAILED: $*"; echo "$*" >"$KEEP/failed.txt"; exit 1; }

step "the machine"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true
nproc; free -g | sed -n 2p; df -h "$WORK" | tail -1
tar xzf "$CODE/primnox.tgz" -C "$WORK" || fail "the code didn't unpack"

# TRY=1: the same steps with next to nothing in the model and nothing installed, to try this script on any PC.
TINY=()
if [ "${TRY:-}" = 1 ]; then
  TINY=(--tiny)
else
  step "what it needs"
  python -m pip install -q "transformers==5.27.1" "peft==0.22.0" "accelerate==1.16.0" "huggingface_hub>=1.0" || fail "pip"
  # The exam has a server of its own, which brings its own torch. psutil and httpx are what the app's tools ask for.
  python -m venv "$WORK/serve" && "$WORK/serve/bin/pip" install -q "vllm==0.35.0" freezegun psutil httpx || echo "vllm isn't there: no exam on this machine"
fi

exam() { # <model folder or name> <what to call it>
  [ -x "$WORK/serve/bin/vllm" ] || return 0
  step "exam: $2"
  "$WORK/serve/bin/vllm" serve "$1" --served-model-name brain --port 8000 --max-model-len 8192 --gpu-memory-utilization 0.88 \
    --limit-mm-per-prompt '{"image":0,"video":0,"audio":0}' >"$KEEP/serve-$2.txt" 2>&1 &
  local pid=$!
  for _ in $(seq 240); do
    curl -sf http://127.0.0.1:8000/v1/models >/dev/null && break
    kill -0 $pid 2>/dev/null || { echo "the server stopped:"; tail -20 "$KEEP/serve-$2.txt"; return 0; }
    sleep 3
  done
  "$WORK/serve/bin/python" "$WORK/scripts/brain/exam.py" --url http://127.0.0.1:8000 --model brain --workers 6 --out "$KEEP/exam-$2.json" | tee "$KEEP/exam-$2.txt" | tail -3
  if [ "$2" = before ] && [ -f "$CODE/questions.json" ] && [ "${ONLY:-}" != exam ]; then
    step "what it can do already, so that it stays"
    "$WORK/serve/bin/python" "$WORK/scripts/brain/lessons/replay.py" --url http://127.0.0.1:8000 --questions "$CODE/questions.json" --out "$WORK/replay.jsonl"
  fi
  kill $pid; wait $pid 2>/dev/null
  sleep 5
}

[ "${SKIP_BASE_EXAM:-}" = 1 ] || exam "$BASE" before
[ "${ONLY:-}" = exam ] && { echo "done" >"$KEEP/done.txt"; exit 0; }

LESSONS=("$CODE"/*.jsonl)
[ -s "$WORK/replay.jsonl" ] && LESSONS+=("$WORK/replay.jsonl")
step "learning from $(cat "${LESSONS[@]}" | wc -l) lessons"
python "$WORK/scripts/brain/train/train.py" --base "$BASE" --lessons "${LESSONS[@]}" --out "$WORK/round" --rounds "${ROUNDS:-2}" --rate "${RATE:-2e-4}" --rank "${RANK:-32}" \
  --room "${ROOM:-16000}" --hours "${HOURS:-0}" "${TINY[@]}" || fail "the training stopped"
cp -R "$WORK/round/learnt" "$KEEP/"

exam "$WORK/round/whole" after

step "one file for a normal PC"
bash "$WORK/scripts/brain/train/to_file.sh" "$WORK/round/whole" "$KEEP/brain-q4.gguf" "$WORK" || fail "the file wasn't made"
ls -la "$KEEP"
echo "done" >"$KEEP/done.txt"
step "done"
