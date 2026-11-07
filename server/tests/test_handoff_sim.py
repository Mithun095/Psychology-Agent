from eval.handoff_sim import SCENARIOS, SimConfig, simulate


def test_ladder_fallback_never_misses():
    for cfg in SCENARIOS.values():
        assert simulate(cfg, "ladder_fallback")["missed_pct"] == 0


def test_broadcast_misses_when_nobody_present():
    cfg = SimConfig(n_counsellors=2, p_available=0.02, n=2000, seed=1)
    assert simulate(cfg, "broadcast")["missed_pct"] > 50


def test_ladder_beats_broadcast_on_misses():
    cfg = SCENARIOS["typical_glasner"]
    assert simulate(cfg, "ladder")["missed_pct"] < simulate(cfg, "broadcast")["missed_pct"]


def test_deterministic_with_seed():
    cfg = SimConfig(n=500, seed=3)
    assert simulate(cfg, "ladder") == simulate(cfg, "ladder")
