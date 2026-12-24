cd /c/project
sleep 10
for u in http://127.0.0.1:4119/v1/models http://127.0.0.1:4109/conversations; do curl -sf -m 10 -o /dev/null $u || { echo "Error: $u is down, not running"; exit 1; }; done
S=$RANDOM$RANDOM
echo seed=$S
mkdir -p scripts/cua_scenarios/results
python scripts/cua_scenarios/generate.py --seed $S --count 20 > scripts/cua_scenarios/results/fresh-$S.json
backend/venv/Scripts/python.exe scripts/cua_scenarios/run.py --ids CUA-007,CUA-009,CUA-011,CUA-012,CUA-013,CUA-014 --timeout 300
backend/venv/Scripts/python.exe scripts/cua_scenarios/run.py --catalogue scripts/cua_scenarios/results/fresh-$S.json --timeout 300
echo ROUND_DONE
