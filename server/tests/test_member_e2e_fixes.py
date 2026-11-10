"""Member e2e fixes: a gentle greeting after recent risk, and screener history that
carries each scale's title and maximum (stored results only keep the score)."""
import pytest

from app.services import brain

pytestmark = pytest.mark.anyio


async def test_greeting_is_gentle_when_card_shows_recent_risk(monkeypatch):
    async def upbeat(profile):
        return "Hey there! 🌟 So great to see you!"
    monkeypatch.setattr(brain, "_greet", upbeat)
    for risk in ("medium", "high", "critical"):
        assert await brain.generate_greeting({"turn_count": 3, "current_risk": risk}) == brain.GENTLE_RETURN_GREETING
    for profile in (None, {"turn_count": 3, "current_risk": "low"}, {"turn_count": 3}):
        assert await brain.generate_greeting(profile) == "Hey there! 🌟 So great to see you!"


async def test_screener_history_has_title_and_max(db):
    from app.api.v1.screeners import get_results
    from app.services.screeners import submit_screener
    await submit_screener("u1", "phq9", [0] * 9)
    await submit_screener("u1", "ema_sleep", [2])
    results = (await get_results(screener=None, current_user={"id": "u1"}))["results"]
    by_id = {r["screener"]: r for r in results}
    assert (by_id["phq9"]["title"], by_id["phq9"]["max_score"]) == ("PHQ-9", 27)
    assert by_id["ema_sleep"]["max_score"] == 5
