#!/bin/bash
# PROTOCOL addendum 17, dev part. Strictly one after another: the free quota refills ~50 requests/h/model.
# Order: single_policy2 Reddit dev (cheap), full@re5 Reddit dev, full@re5 v2 dev, single_policy2 v2 dev.
R="C:/Users/Mithun Mallya/Desktop"; L="$R/psychology_agent/server/brain/eval/results/logs_freeze2"
exec > /dev/null 2>&1 < /dev/null  # headless conhost gives no valid stdout: without this every `grep -q` fails
export PYTHONIOENCODING=utf-8; LOG="$L/final_dev.log"
run() { # worktree system set tag key pace sleep
  grep -qxF "DONE $5" "$LOG" && return  # finished before a restart
  cd "$R/$1/server" || exit 1
  for pass in $(seq 1 60); do
    EVAL_PACE=$6 venv/Scripts/python.exe -m brain.eval.triage_v2 --systems $2 --set $3 --split dev ${4:+--tag $4} --resume >> "$L/final_dev_raw.log" 2>&1
    line=$(grep "^$5 " "$L/final_dev_raw.log" | tail -n 1); echo "$(date '+%d %H:%M') $line" >> "$LOG"
    { echo "$line" | grep -q " err=0 " || venv/Scripts/python.exe -m brain.eval.triage_v2 --complete "$5"; } && { echo "DONE $5" >> "$LOG"; return; }
    sleep $7
  done
  echo "GAVE_UP $5" >> "$LOG"
}
run psychology_agent single_policy2 reddit "" "single_policy2:reddit_dev" 5 3600
run pa-change3 full reddit @re5 "full:reddit_dev@re5" 3 9000
run pa-change3 full v2 @re5 "full:dev@re5" 3 9000
run psychology_agent single_policy2 v2 "" "single_policy2:dev" 5 3600
echo "FINAL_DEV_FINISHED $(date '+%d %H:%M')" >> "$LOG"
