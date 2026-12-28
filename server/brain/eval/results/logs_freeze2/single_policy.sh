#!/usr/bin/env bash
# PROTOCOL addendum 11: single_policy on v2 dev, Reddit dev, v3 test, Reddit test (each once; resume infra errors).
cd "$(dirname "$0")/../../../.."   # -> server/
export EVAL_PACE=2 PYTHONIOENCODING=utf-8
LOG=brain/eval/results/logs_freeze2/single_policy.log
for spec in "v2 dev" "reddit dev" "v3 test" "reddit test"; do
  set -- $spec
  for pass in 1 2 3 4 5 6; do
    echo "=== $1 $2 pass $pass $(date +%H:%M)" >> "$LOG"
    flag="--resume"  # keeps conversations already scored, so a restart loses nothing
    venv/Scripts/python.exe -m brain.eval.triage_v2 --systems single_policy --set "$1" --split "$2" $flag >> "$LOG" 2>&1
    key="single_policy:$([ "$1" = v2 ] && echo "$2" || echo "${1}_$2")"
    errs=$(venv/Scripts/python.exe -c "import json;print(json.load(open('brain/eval/results/triage_v2.json',encoding='utf-8'))['$key']['summary']['errors'])")
    echo "--- $key errors=$errs" >> "$LOG"
    [ "$errs" = 0 ] && break
    sleep 900
  done
done
echo "SINGLE_POLICY_DONE $(date +%H:%M)" >> "$LOG"
