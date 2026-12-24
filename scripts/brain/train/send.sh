#!/bin/bash
# send.sh <name> <machine> <hours> [SETTING=value ...]: packs the code and the lessons, puts them behind the door, and
# starts the machine. The lessons are the files in $LESSONS. Needs PRIMNOX_BRAIN_KEYS or the two settings door.py names.
set -euo pipefail
NAME=$1 MACHINE=$2 HOURS=$3
shift 3
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
IMAGE_TAG=${IMAGE_TAG:-2.10.0-gpu-py313-cu130-ubuntu22.04-sagemaker}
PACK=$(mktemp -d)
# The app's code without its data: the exam runs through it.
tar czf "$PACK/primnox.tgz" -C "$ROOT" --exclude=__pycache__ --exclude="*.pyc" --exclude="*.onnx" --exclude="*.db" backend/primnox2 scripts/brain
cp "$HERE/run.sh" "$PACK/run.sh"
for f in ${LESSONS:-}; do cp "$f" "$PACK/"; done
ls -la "$PACK"
REGION=$(python3 "$HERE/../door.py" state | python3 -c "import json,sys; print(json.load(sys.stdin)['region'])")
for f in "$PACK"/*; do python3 "$HERE/../door.py" put "$f" "code/$NAME/$(basename "$f")"; done
python3 - "$NAME" "$MACHINE" "$HOURS" "763104351884.dkr.ecr.$REGION.amazonaws.com/pytorch-training:$IMAGE_TAG" "$@" <<'PY' >"$PACK/job.json"
import json
import sys
name, machine, hours, image, *settings = sys.argv[1:]
print(json.dumps({"name": f"primnox-{name}", "machine": machine, "hours": float(hours), "image": image, "code": f"code/{name}/", "settings": dict(s.split("=", 1) for s in settings)}))
PY
python3 "$HERE/../door.py" train "$(cat "$PACK/job.json")"
