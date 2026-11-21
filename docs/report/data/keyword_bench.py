"""Time the keyword safety check per message on the current build -> keyword_bench.json.

  server/venv/bin/python docs/report/data/keyword_bench.py
"""
import json, statistics, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "server/brain"))
from tools.crisis import detect_crisis  # noqa: E402

D = ROOT / "server/brain/eval/data"
msgs = [t for f in ("crisis_v2_dev", "crisis_v2_test", "benign_v2_dev", "benign_v2_test")
        for it in json.loads((D / f"{f}.json").read_text()) for t in it["turns"]]
for m in msgs:
    detect_crisis(m)  # warm the compiled patterns
us = []
for _ in range(20):
    for m in msgs:
        t0 = time.perf_counter(); detect_crisis(m); us.append((time.perf_counter() - t0) * 1e6)
us.sort()
out = {"commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip(),
       "messages": len(msgs), "calls": len(us), "mean_us": round(statistics.mean(us), 1),
       "sd_us": round(statistics.stdev(us), 1), "p50_us": round(us[len(us) // 2], 1), "p99_us": round(us[int(len(us) * .99)], 1)}
(Path(__file__).parent / "keyword_bench.json").write_text(json.dumps(out, indent=1))
print(out)
