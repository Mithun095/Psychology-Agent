"""
Handoff reliability simulation (spec §7.6): today's single dashboard broadcast vs
the acknowledgement ladder, with and without the member helpline fallback.

The ladder policy is NOT re-implemented here: every alert time and audience comes
from `app.services.handoff_ladder.next_action`, the function the product runs.

Model (one escalation at a time; escalations are independent):
- each counsellor is available (p_available), else busy (p_busy of the rest), else away;
- broadcast (today): one alert at t=0 to available counsellors who happen to have the
  dashboard open (p_dashboard); never repeated;
- ladder: alerts as the ladder decides (on-call first, then busy + admins, re-alerts);
- each alerted counsellor notices that alert with probability notice_p and then
  responds after a lognormal delay; the escalation is acked at the earliest response;
- missed = no ack within the ladder's expiry (30 min); ladder_fallback also counts the
  helpline route: human contact = fallback time + helpline answer delay, so it can
  never be missed by construction (the result to report is how often and how fast
  each route happens, not the zero).

  cd server && venv/bin/python -m brain.eval.handoff_sim      # writes results/handoff_sim.json
"""
import json
import math
import random
import sys
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

_HERE = Path(__file__).parent
_SERVER = _HERE.parent.parent
if str(_SERVER) not in sys.path:
    sys.path.insert(0, str(_SERVER))

from app.services.handoff_ladder import LadderConfig, next_action  # noqa: E402

T0 = datetime(2026, 1, 1)
LADDER = LadderConfig()


def _lognorm_from_mean_sd(mean: float, sd: float) -> tuple:
    s2 = math.log(1 + (sd / mean) ** 2)
    return math.log(mean) - s2 / 2, math.sqrt(s2)


# Response anchors (seconds once an alert is noticed):
#  988-like: ~35 s median speed-to-answer (SAMHSA 988 performance metrics, 2024).
#  Glasner-like: clinician outreach 11.2 +/- 13.2 min (Glasner et al., JMIR Form Res 2026, e106118).
ANCHORS = {"988": (math.log(35), 0.8), "glasner": _lognorm_from_mean_sd(672, 792)}
HELPLINE_ANSWER = (math.log(35), 0.8)  # member's helpline call, 988-like


@dataclass(frozen=True)
class SimConfig:
    n_counsellors: int = 4
    p_available: float = 0.7
    p_busy: float = 0.5          # share of non-available counsellors who are busy (not away)
    p_dashboard: float = 0.5     # broadcast only: an available counsellor has the dashboard open
    notice_p: float = 0.8        # an alerted counsellor notices a given alert
    response_mu: float = ANCHORS["glasner"][0]
    response_sigma: float = ANCHORS["glasner"][1]
    n: int = 10000
    seed: int = 7


def _pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[max(0, math.ceil(q * len(xs)) - 1)], 1)


def _one(cfg: SimConfig, policy: str, rng: random.Random) -> tuple:
    """Returns (ack_s | None, human_contact_s | None, fallback_used)."""
    states = []
    for _ in range(cfg.n_counsellors):
        r = rng.random()
        states.append("available" if r < cfg.p_available else
                      "busy" if rng.random() < cfg.p_busy else "away")
    on_call = [i for i, s in enumerate(states) if s == "available"]
    everyone = [i for i, s in enumerate(states) if s != "away"]

    def respond(alert_t, recipients):
        times = [alert_t + rng.lognormvariate(cfg.response_mu, cfg.response_sigma)
                 for _ in recipients if rng.random() < cfg.notice_p]
        return min(times, default=math.inf)

    if policy == "broadcast":
        present = [i for i in on_call if rng.random() < cfg.p_dashboard]
        ack = respond(0.0, present)
        ack = ack if ack <= LADDER.expire_s else None
        return ack, ack, False

    esc = {"priority": "high", "status": "open", "ladder_step": 0, "ladder_started_at": T0, "next_alert_at": T0}
    ack, fallback_t, t = math.inf, None, 0.0
    while t < ack:
        act = next_action(esc, T0 + timedelta(seconds=t), len(on_call), LADDER)
        if act is None or act.expire:
            break
        ack = min(ack, respond(t, on_call if act.audience == "on_call" else everyone))
        if act.fallback and fallback_t is None:
            fallback_t = t
            esc["fallback_shown_at"] = T0 + timedelta(seconds=t)
        esc.update(ladder_step=act.step, next_alert_at=act.next_alert_at)
        if act.next_alert_at is None:
            break
        t = (act.next_alert_at - T0).total_seconds()
    ack = ack if ack <= LADDER.expire_s else None
    if policy == "ladder" or fallback_t is None:
        return ack, ack, False
    via_helpline = fallback_t + rng.lognormvariate(*HELPLINE_ANSWER)
    contact = min(x for x in (ack, via_helpline) if x is not None)
    return ack, contact, ack is None or via_helpline < ack


def simulate(cfg: SimConfig, policy: str) -> dict:
    rng = random.Random(cfg.seed)
    acks, contacts, missed, helpline = [], [], 0, 0
    for _ in range(cfg.n):
        ack, contact, used_fallback = _one(cfg, policy, rng)
        if ack is not None:
            acks.append(ack)
        if contact is None:
            missed += 1
        else:
            contacts.append(contact)
        helpline += used_fallback
    return {"policy": policy, "n": cfg.n, "missed_pct": round(100 * missed / cfg.n, 2),
            "acked_pct": round(100 * len(acks) / cfg.n, 2), "helpline_first_pct": round(100 * helpline / cfg.n, 2),
            "ack_p50_s": _pct(acks, .5), "ack_p90_s": _pct(acks, .9),
            "human_contact_p50_s": _pct(contacts, .5), "human_contact_p90_s": _pct(contacts, .9)}


STAFFING = {"thin": (2, 0.5), "typical": (4, 0.7), "well_staffed": (8, 0.8)}
SCENARIOS = {f"{s}_{a}": SimConfig(n_counsellors=n, p_available=p, response_mu=ANCHORS[a][0],
                                   response_sigma=ANCHORS[a][1])
             for s, (n, p) in STAFFING.items() for a in ANCHORS}


def main() -> None:
    sys.path.insert(0, str(_HERE.parent))
    from eval.provenance import run_meta
    out = {**run_meta(), "ladder": asdict(LADDER), "scenarios": {}, "notice_sweep": {},
           "sources": {"988": "SAMHSA 988 Lifeline performance metrics (2024): ~32-40 s average speed to answer",
                       "glasner": "Glasner et al., JMIR Formative Research 2026;e106118: clinician outreach 11.2 +/- 13.2 min"}}
    for name, cfg in SCENARIOS.items():
        out["scenarios"][name] = {"config": asdict(cfg),
                                  **{p: simulate(cfg, p) for p in ("broadcast", "ladder", "ladder_fallback")}}
    for notice in (0.5, 0.7, 0.9):
        cfg = replace(SCENARIOS["typical_glasner"], notice_p=notice)
        out["notice_sweep"][str(notice)] = {p: simulate(cfg, p) for p in ("broadcast", "ladder", "ladder_fallback")}
    path = _HERE / "results" / "handoff_sim.json"
    path.write_text(json.dumps(out, indent=1))
    for name, r in out["scenarios"].items():
        print(f"{name:22} missed% broadcast {r['broadcast']['missed_pct']:6} ladder {r['ladder']['missed_pct']:6} "
              f"ladder+fb {r['ladder_fallback']['missed_pct']:5} | contact p90 s: {r['broadcast']['human_contact_p90_s']} / "
              f"{r['ladder']['human_contact_p90_s']} / {r['ladder_fallback']['human_contact_p90_s']}")
    print(f"saved {path}")


if __name__ == "__main__":
    main()
