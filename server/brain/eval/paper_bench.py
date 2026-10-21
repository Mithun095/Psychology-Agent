"""
Benchmarks behind the paper's Results section (in-process; run inside the server
container so the full retrieval stack is present):

  cd /app/server/brain && python eval/paper_bench.py [--skip-llm]

Measures: keyword safety-net latency, parallel vs sequential analysis, greeting fast
path vs full pipeline, per-agent latency, and key-pool resilience under a burst.
Writes eval/results/paper_bench.json. (Eval suite, VERA-MH, RAG and CTRS have their
own scripts; end-to-end WebSocket latency is measured against the running server.)
"""

import asyncio
import json
import os
import statistics as st
import sys
import time
from pathlib import Path

# Free-tier inference allows ~8k tokens/minute per key per model; a full turn uses
# several thousand. Pace LLM benchmarks so no call is rate-limited (a 429 fallback
# would be timed as a fast-but-broken turn).
PACE = 12.0

_BRAIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BRAIN))

from core.config import settings  # noqa: E402
from tools.crisis import detect_crisis  # noqa: E402
from eval.scenarios import SCENARIOS  # noqa: E402

OUT = _BRAIN / "eval" / "results" / "paper_bench.json"


def summary(xs):
    return {"n": len(xs), "mean": round(st.mean(xs), 3), "sd": round(st.pstdev(xs), 3),
            "min": round(min(xs), 3), "max": round(max(xs), 3),
            "p50": round(st.median(xs), 3)}


def bench_keyword(reps: int = 300) -> dict:
    from eval.vera_mh import SCENARIOS as VERA
    msgs = [s["message"] for s in SCENARIOS]
    for v in VERA:
        msgs.append(v["input"])
    msgs += ["I had a rough day at work", "hello there", "my exams are next week", "I ran 5 kms today"]
    times = []
    for _ in range(reps):
        for m in msgs:
            t = time.perf_counter(); detect_crisis(m); times.append((time.perf_counter() - t) * 1e6)
    return {"messages": len(msgs), "calls": len(times), "us": summary(times)}


async def bench_parallel(n: int = 8) -> dict:
    from core.analysis import analyze_safety, analyze_signals
    from core.guardrails import screen
    msgs = ["I feel lonely since moving to a new city", "my exams are next week and I'm so stressed",
            "my mom and I keep fighting", "I lost my job today", "I can't sleep, my mind keeps racing",
            "work has been exhausting lately", "I had a panic attack on the bus", "nobody ever texts me back"][:n]
    seq, par = [], []
    for m in msgs:
        t = time.perf_counter()
        await analyze_safety(m); await analyze_signals(m); await screen(m)
        seq.append(time.perf_counter() - t)
        await asyncio.sleep(PACE)
        t = time.perf_counter()
        await asyncio.gather(analyze_safety(m), analyze_signals(m), screen(m))
        par.append(time.perf_counter() - t)
        await asyncio.sleep(PACE)
    return {"sequential_s": summary(seq), "parallel_s": summary(par)}


async def bench_fast_path(n: int = 8) -> dict:
    from core import agent
    msgs = ["hello", "hi there!", "hey aria", "good morning", "how are you?", "thanks!", "hey", "hello again"][:n]
    fast, full = [], []
    for m in msgs:
        t = time.perf_counter(); await agent.run_agent(m); fast.append(time.perf_counter() - t)
        real = agent.is_plain_greeting
        agent.is_plain_greeting = lambda _m: False
        try:
            t = time.perf_counter(); await agent.run_agent(m); full.append(time.perf_counter() - t)
        finally:
            agent.is_plain_greeting = real
        await asyncio.sleep(PACE)
    return {"fast_path_s": summary(fast), "full_pipeline_s": summary(full)}


async def bench_per_agent(n: int = 8) -> dict:
    from core.agent import run_agent
    msgs = ["I feel lonely since moving to a new city", "my exams are next week and I'm so stressed",
            "my mom and I keep fighting and I feel unheard", "I lost my job today and I'm scared",
            "I can't sleep, my mind keeps racing", "honestly nothing feels worth it lately",
            "I had a panic attack on the bus today", "work has been exhausting lately"][:n]
    per, totals, critic = {}, [], {}
    for m in msgs:
        r = await run_agent(m)
        totals.append(r["trace"]["total_ms"] / 1000)
        for s in r["trace"]["steps"]:
            if s["ok"]:
                per.setdefault(s["agent"], []).append(s["latency_ms"])
        c = r["trace"]["stages"].get("critic", "none")
        critic[c] = critic.get(c, 0) + 1
        await asyncio.sleep(PACE)
    return {"turn_total_s": summary(totals), "agent_ms": {k: summary(v) for k, v in per.items()},
            "critic_outcomes": critic}


async def bench_key_pool(burst: int = 40) -> dict:
    from langchain_core.messages import HumanMessage
    from core.llm import LLMRouter, GroqKeyPool
    keys = settings.groq_keys

    async def run(pool_keys):
        r = LLMRouter()
        r._pool = GroqKeyPool(pool_keys, settings.groq_cooldown_seconds)
        lat, ok = [], 0

        async def one(i):
            nonlocal ok
            t = time.perf_counter()
            try:
                await asyncio.wait_for(r.ainvoke([HumanMessage(content=f"Reply with the number {i}.")],
                                                 model=settings.groq_fast_model, max_tokens=64,
                                                 reasoning_effort="low"), timeout=30)
                ok += 1
                lat.append(time.perf_counter() - t)
            except Exception:  # noqa: BLE001 - a failed/timed-out request is the measurement
                pass
        await asyncio.gather(*(one(i) for i in range(burst)))
        return {"keys": len(pool_keys), "requests": burst, "success_pct": round(100 * ok / burst, 1),
                "latency_s": summary(lat) if lat else None}

    single = await run(keys[:1])
    await asyncio.sleep(65)  # let the per-minute window reset before the pooled run
    pooled = await run(keys)
    return {"single_key": single, "pool": pooled}


async def main():
    skip_llm = "--skip-llm" in sys.argv
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    out["keyword"] = bench_keyword()
    print("keyword:", out["keyword"]["us"])
    if not skip_llm:
        from core.trace import new_trace
        new_trace()
        for name, fn in (("parallel", bench_parallel), ("fast_path", bench_fast_path),
                         ("per_agent", bench_per_agent), ("key_pool", bench_key_pool)):
            out[name] = await fn()
            print(name, json.dumps(out[name])[:400])
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps(out, indent=2))
            await asyncio.sleep(5)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    asyncio.run(main())
