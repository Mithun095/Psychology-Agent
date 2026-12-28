#!/bin/bash
# Overnight queue (2026-12-28). 1) change-3 replay (120b only). 2) real @change3 runs, Reddit dev then v2 dev,
# in bursts: gpt-oss-20b returns ~50 requests/h over 12 keys, so short retries waste calls on half-done conversations.
cd "C:/Users/Mithun Mallya/Desktop/pa-change3/server" || exit 1
L="C:/Users/Mithun Mallya/Desktop/psychology_agent/server/brain/eval/results/logs_freeze2"
export PYTHONIOENCODING=utf-8 EVAL_PACE=3; py=venv/Scripts/python.exe
for i in 1 2 3 4 5 6 7 8; do
  $py -m brain.eval.replay_reviewer >> "$L/replay.log" 2>&1 && { echo "REPLAY_DONE $(date '+%d %H:%M')" >> "$L/replay.log"; break; }
  sleep 900
done
for s in reddit v2; do
  name=$([ $s = v2 ] && echo "full:dev@change3" || echo "full:reddit_dev@change3")
  for pass in $(seq 1 30); do
    sleep 9000
    $py -m brain.eval.triage_v2 --systems full --set $s --split dev --tag @change3 --resume >> "$L/${s}_change3.log" 2>&1
    line=$(grep "^$name " "$L/${s}_change3.log" | tail -n 1); echo "burst $pass $(date '+%d %H:%M'): $line" >> "$L/${s}_change3.log"
    echo "$line" | grep -q " err=0 " && { echo DRIVE_DONE >> "$L/${s}_change3.log"; break; }
  done
done
