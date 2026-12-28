#!/bin/bash
# Change-4 replay (120b only), resumed every 30 min until every turn is scored.
cd "C:/Users/Mithun Mallya/Desktop/pa-change3/server" || exit 1
L="C:/Users/Mithun Mallya/Desktop/psychology_agent/server/brain/eval/results/logs_freeze2"
export PYTHONIOENCODING=utf-8
for i in $(seq 1 40); do
  venv/Scripts/python.exe -m brain.eval.replay_evidence >> "$L/evidence.log" 2>&1 && { echo "EVIDENCE_DONE $(date '+%d %H:%M')" >> "$L/evidence.log"; exit 0; }
  sleep 1800
done
echo EVIDENCE_GAVE_UP >> "$L/evidence.log"
