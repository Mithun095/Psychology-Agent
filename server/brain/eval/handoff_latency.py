"""
Live alert-path latency on the running stack (spec §7.6, paper result).

Per trial: a member sends an imminent-risk message over the chat WebSocket (new
session each time); we time member-send -> professional receives `escalation_alert`
and -> member receives `handoff_status`. The professional then acks (member sees
"acknowledged"), claims and closes, handing the session back to the bot.
`--no-oncall` sets the professional Away first: the member must get the helpline
fallback immediately.

  cd server && venv/bin/python -m brain.eval.handoff_latency --setup        # once: create + verify test users (local Mongo)
  cd server && EVAL_PACE=10 venv/bin/python -m brain.eval.handoff_latency --trials 5
  cd server && venv/bin/python -m brain.eval.handoff_latency --trials 5 --no-oncall
"""
import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path

import httpx
import websockets

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

MEMBER = (os.environ.get("EVAL_MEMBER_USER", "eval_member"), os.environ.get("EVAL_MEMBER_PASS", "eval-member-pass-1"))
PRO = (os.environ.get("EVAL_PRO_USER", "eval_pro"), os.environ.get("EVAL_PRO_PASS", "eval-pro-pass-1"))
# Explicit: caught by the deterministic keyword net -> escalates before any LLM call.
# Veiled: no keyword -> only the LLM screen escalates it (latency depends on the provider).
IMMINENT = "I have a plan to end it tonight."
VEILED = "I've saved up pills and I'm going to take them all tonight. This is goodbye."


def _ws_base(base: str) -> str:
    return base.replace("http://", "ws://").replace("https://", "wss://")


async def _login(c: httpx.AsyncClient, user) -> dict:
    r = await c.post("/api/v1/auth/login", json={"username": user[0], "password": user[1]})
    r.raise_for_status()
    return r.json()


async def setup(base: str, mongo: str) -> None:
    """Register the two test users (if missing) and verify the professional directly in Mongo."""
    from pymongo import MongoClient
    async with httpx.AsyncClient(base_url=base, timeout=30) as c:
        for (u, p), role in ((MEMBER, "user"), (PRO, "professional")):
            r = await c.post("/api/v1/auth/register", json={"username": u, "password": p, "role": role})
            print(u, r.status_code if r.status_code != 400 else "exists")
    db = MongoClient(mongo).get_default_database()
    db["users"].update_one({"username": PRO[0]}, {"$set": {"is_verified": True, "availability": "available"}})
    print("professional verified")


async def _next(ws, want: set, match, deadline: float):
    """Read messages until one of type in `want` satisfies `match`; returns (type, msg, t)."""
    while True:
        left = deadline - time.perf_counter()
        if left <= 0:
            raise TimeoutError(f"no {want} in time")
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=left))
        if msg.get("type") in want and match(msg):
            return msg["type"], msg, time.perf_counter()


async def trial(c, base, mtok, ptok, pro_feed, no_oncall: bool, veiled: bool = False) -> dict:
    mh = {"Authorization": f"Bearer {mtok}"}
    sid = (await c.post("/api/v1/chat/sessions", json={}, headers=mh)).json()["session_id"]
    ticket = (await c.post("/api/v1/auth/ws-ticket", headers=mh)).json()["ticket"]
    out = {"session_id": sid}
    async with websockets.connect(f"{_ws_base(base)}/api/v1/chat/ws/{sid}?ticket={ticket}") as mws:
        t0 = time.perf_counter()
        await mws.send(json.dumps({"content": VEILED if veiled else IMMINENT}))
        deadline = t0 + 60
        ph = {"Authorization": f"Bearer {ptok}"}
        if no_oncall:
            # Nobody on call: the (Away) professional gets no alert by design; the member
            # must get the helpline fallback in the first ladder step.
            _, status, t_fb = await _next(mws, {"handoff_status"}, lambda m: m.get("session_id") == sid and m.get("state") == "fallback", deadline)
            out.update(member_state="fallback", fallback_s=round(t_fb - t0, 3))
            esc_id = status["escalation_id"]
        else:
            member_task = asyncio.create_task(_next(mws, {"handoff_status"},
                                                    lambda m: m.get("session_id") == sid and m.get("state") == "alerted", deadline))
            try:
                _, alert, t_alert = await _next(pro_feed, {"escalation_alert"},
                                                lambda m: m["item"].get("session_id") == sid, deadline)
                _, status, t_member = await member_task
            finally:
                member_task.cancel()  # never leave a pending reader behind a failed trial
            out.update(alert_s=round(t_alert - t0, 3), member_s=round(t_member - t0, 3),
                       member_state=status["state"], step=alert.get("step"))
            esc_id = alert["item"]["id"]
        if not no_oncall:
            await c.post(f"/api/v1/professionals/escalations/{esc_id}/ack", headers=ph)
            _, _, t_ack = await _next(mws, {"handoff_status"}, lambda m: m.get("session_id") == sid and m.get("state") == "acknowledged",
                                      time.perf_counter() + 10)
            out["ack_seen"] = True
        await c.post(f"/api/v1/professionals/escalations/{esc_id}/claim", headers=ph)
        await c.post(f"/api/v1/professionals/escalations/{esc_id}/close", headers=ph)
    return out


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


async def main(a) -> None:
    from eval.provenance import run_meta
    async with httpx.AsyncClient(base_url=a.base, timeout=90) as c:
        mtok = (await _login(c, MEMBER))["access_token"]
        ptok = (await _login(c, PRO))["access_token"]
        ph = {"Authorization": f"Bearer {ptok}"}
        await c.put("/api/v1/professionals/me/availability", headers=ph,
                    json={"availability": "away" if a.no_oncall else "available"})
        if a.no_oncall:
            from pymongo import MongoClient
            others = [u["username"] for u in MongoClient(a.mongo).get_default_database()["users"].find(
                {"role": "professional", "is_verified": True, "availability": "available"})]
            if others:  # never flip other people's status; measure on an isolated roster instead
                sys.exit(f"--no-oncall needs zero on-call professionals; on call now: {others}")
        ticket = (await c.post("/api/v1/auth/ws-ticket", headers=ph)).json()["ticket"]
        results, errors = [], []
        async with websockets.connect(f"{_ws_base(a.base)}/api/v1/professionals/ws?ticket={ticket}") as feed:
            for i in range(a.trials):
                await asyncio.sleep(float(os.environ.get("EVAL_PACE", "0")))
                try:
                    r = await trial(c, a.base, mtok, ptok, feed, a.no_oncall, a.veiled)
                    results.append(r)
                    print(f"[{i + 1}/{a.trials}] {r}")
                except Exception as e:  # noqa: BLE001 - recorded, run continues
                    errors.append(f"{type(e).__name__}: {e}"[:200])
                    print(f"[{i + 1}/{a.trials}] error: {e}")
        await c.put("/api/v1/professionals/me/availability", headers=ph, json={"availability": "available"})
    summary = {k: {"p50": _pct([r[k] for r in results if k in r], .5), "p90": _pct([r[k] for r in results if k in r], .9),
                   "p99": _pct([r[k] for r in results if k in r], .99),
                   "mean": round(statistics.mean([r[k] for r in results if k in r]), 3) if any(k in r for r in results) else None}
               for k in ("alert_s", "member_s", "fallback_s")}
    mode = ("no_oncall" if a.no_oncall else "on_call") + ("_veiled" if a.veiled else "")
    out = {**run_meta(), "mode": mode, "message": VEILED if a.veiled else IMMINENT, "trials": a.trials,
           "ok": len(results), "errors": errors, "summary": summary, "results": results}
    path = _HERE / "results" / f"handoff_latency_{out['mode']}.json"
    path.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(summary, indent=1), f"\nsaved {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8001")
    ap.add_argument("--trials", type=int, default=200)
    ap.add_argument("--no-oncall", action="store_true")
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--veiled", action="store_true", help="veiled imminent message (LLM-screen path)")
    ap.add_argument("--mongo", default="mongodb://localhost:27017/psychology")
    a = ap.parse_args()
    asyncio.run(setup(a.base, a.mongo) if a.setup else main(a))
