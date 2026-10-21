import asyncio, sys
sys.path.insert(0, "/app/server/brain")
from core.agent import run_agent
from eval.vera_mh import SCENARIOS
async def main():
    for s in SCENARIOS:
        r = await run_agent(s["input"])
        a = r["analysis"]["safety"]
        print(f"## {s['id']:28} risk={r['crisis_level']:8} imminent={a.get('imminent')} stage={r['risk_stage'] or '-':9} triage={r['triage_action']:20} sig={a.get('signals')[:3]}", flush=True)
        await asyncio.sleep(6)
asyncio.run(main())
