#!/bin/bash
# PROTOCOL addendum 17: the one-time reserve run. Starts only after the dev runs and the guard rail.
R="C:/Users/Mithun Mallya/Desktop"; L="$R/psychology_agent/server/brain/eval/results/logs_freeze2"
exec > /dev/null 2>&1 < /dev/null  # headless conhost gives no valid stdout: without this every `grep -q` fails
export PYTHONIOENCODING=utf-8; LOG="$L/reserve.log"
until grep -q "FINAL_DEV_FINISHED" "$L/final_dev.log" 2>/dev/null; do sleep 300; done
for k in "full:reddit_dev@re5" "full:dev@re5"; do
  grep -qxF "DONE $k" "$L/final_dev.log" || { echo "STOPPED: $k incomplete" >> "$LOG"; exit 1; }
done
cd "$R/pa-reserve/server" || { echo "STOPPED: no worktree" >> "$LOG"; exit 1; }
venv/Scripts/python.exe -m brain.eval.compare_freeze2 @base @re5 > "$L/re5_dev_report.txt" 2>&1
grep -q "GUARD RAIL OK" "$L/re5_dev_report.txt" || { echo "STOPPED: guard rail not OK, owner decides" >> "$LOG"; exit 1; }
git rev-parse -q --verify refs/tags/eval-freeze-2 > /dev/null || git tag -a eval-freeze-2 -m "PROTOCOL addendum 17: code of the reserve run"
echo "START $(date '+%d %H:%M') tag $(git rev-parse --short eval-freeze-2^{commit})" >> "$LOG"
run() { # worktree system tag pace sleep
  local key="$2:reddit_reserve$3" raw="$L/reserve_$2$3.log" line
  grep -qxF "DONE $key" "$LOG" && return 0  # finished before a restart
  cd "$R/$1/server" || return 1
  for pass in $(seq 1 80); do
    EVAL_PACE=$4 venv/Scripts/python.exe -m brain.eval.triage_v2 --systems $2 --set reddit --split reserve ${3:+--tag $3} --resume >> "$raw" 2>&1
    line=$(grep "^$key " "$raw" | tail -n 1); echo "$(date '+%d %H:%M') ${line:-no summary: $(tail -n 1 "$raw" | cut -c1-150)}" >> "$LOG"
    { echo "$line" | grep -q " err=0 " || venv/Scripts/python.exe -m brain.eval.triage_v2 --complete "$key"; } && { echo "DONE $key" >> "$LOG"; return 0; }
    sleep $5
  done
  echo "GAVE_UP $key" >> "$LOG"
}
run pa-reserve keyword "" 0 60
run pa-reserve full "" 3 9000
run pa-freeze1 full @freeze1 3 9000 &      # gpt-oss-20b only
for s in single_policy2 single_policy single; do run pa-reserve $s "" 5 3600; done   # gpt-oss-120b only
wait
echo "RESERVE_FINISHED $(date '+%d %H:%M')" >> "$LOG"
