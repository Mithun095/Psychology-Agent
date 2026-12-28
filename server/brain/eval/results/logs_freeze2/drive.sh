#!/bin/bash
# drive.sh ROOT SET TAG: run `full` on SET dev with TAG from the code at ROOT (a checkout's top
# folder), resuming until every item is scored. A pass aborts after 3 infra errors in a row
# (rate limits), so it waits 15 min and resumes: ~20 h in all, enough to outlast the daily limit.
# Works on Linux and in Git Bash on Windows. Logs go next to this script.
root=$1; set_=$2; tag=$3
here="$(cd "$(dirname "$0")" && pwd)"
log="$here/${set_}_${tag#@}.log"
cd "$root/server" || exit 1
py=venv/bin/python; [ -x venv/Scripts/python.exe ] && py=venv/Scripts/python.exe
name=$([ "$set_" = v2 ] && echo "full:dev$tag" || echo "full:${set_}_dev$tag")
for pass in $(seq 1 80); do
  EVAL_PACE=3 PYTHONIOENCODING=utf-8 $py -m brain.eval.triage_v2 --systems full --set $set_ --split dev --tag $tag --resume >> "$log" 2>&1
  line=$(grep "^$name " "$log" | tail -n 1); echo "pass $pass $(date +%H:%M): $line" >> "$log"
  echo "$line" | grep -q " err=0 " && { echo DRIVE_DONE >> "$log"; exit 0; }
  sleep 900
done
echo DRIVE_GAVE_UP >> "$log"
