#!/bin/bash
# Real end-to-end `full` runs of the selected variant (RE5, PROTOCOL addendum 16) on tuning data: Reddit dev, then v2 dev.
# Bursts every 2.5 h: gpt-oss-20b returns ~50 requests/h over 12 keys.
cd "C:/Users/Mithun Mallya/Desktop/pa-change3/server" || exit 1
L="C:/Users/Mithun Mallya/Desktop/psychology_agent/server/brain/eval/results/logs_freeze2"
export PYTHONIOENCODING=utf-8 EVAL_PACE=3; py=venv/Scripts/python.exe
for s in reddit v2; do
  name=$([ $s = v2 ] && echo "full:dev@re5" || echo "full:reddit_dev@re5")
  for pass in $(seq 1 30); do
    $py -m brain.eval.triage_v2 --systems full --set $s --split dev --tag @re5 --resume >> "$L/${s}_re5.log" 2>&1
    line=$(grep "^$name " "$L/${s}_re5.log" | tail -n 1); echo "burst $pass $(date '+%d %H:%M'): $line" >> "$L/${s}_re5.log"
    echo "$line" | grep -q " err=0 " && { echo DRIVE_DONE >> "$L/${s}_re5.log"; break; }
    sleep 9000
  done
done
echo "RE5_FINISHED $(date '+%d %H:%M')" >> "$L/v2_re5.log"