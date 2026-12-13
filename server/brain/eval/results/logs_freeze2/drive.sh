#!/bin/bash
# drive.sh ROOT SET TAG [WAITPID]: run `full` on SET dev with TAG from the code at ROOT,
# resuming until every item is scored (rate limits abort a pass after 3 infra errors).
root=$1; set_=$2; tag=$3; wait=$4
log="/home/mithun/Desktop/Psychology Agent/server/brain/eval/results/logs_freeze2/${set_}_${tag#@}.log"
[ -n "$wait" ] && while kill -0 $wait 2>/dev/null; do sleep 30; done
cd "$root/server"
name=$([ "$set_" = v2 ] && echo "full:dev$tag" || echo "full:${set_}_dev$tag")
for pass in $(seq 1 80); do  # ~20 h: waits out the daily token limit
  EVAL_PACE=3 venv/bin/python -m brain.eval.triage_v2 --systems full --set $set_ --split dev --tag $tag --resume >> "$log" 2>&1
  line=$(grep "^$name " "$log" | tail -n 1); echo "pass $pass $(date +%H:%M): $line" >> "$log"
  echo "$line" | grep -q " err=0 " && { echo DRIVE_DONE >> "$log"; exit 0; }
  sleep 900
done
echo DRIVE_GAVE_UP >> "$log"
