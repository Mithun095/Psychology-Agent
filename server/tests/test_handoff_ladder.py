from datetime import datetime, timedelta

from app.services.handoff_ladder import LadderConfig, next_action

T0 = datetime(2026, 11, 8, 12, 0, 0)
CFG = LadderConfig()


def esc(priority="high", step=0, status="open", **kw):
    return {"priority": priority, "status": status, "ladder_step": step,
            "ladder_started_at": T0, "next_alert_at": kw.pop("next_alert_at", None), **kw}


def at(s):
    return T0 + timedelta(seconds=s)


def test_high_step1_at_0_to_on_call():
    a = next_action(esc(), at(0), on_call_count=2, cfg=CFG)
    assert (a.step, a.audience, a.fallback, a.next_alert_at) == (1, "on_call", False, at(60))


def test_high_step2_at_60_without_ack():
    a = next_action(esc(step=1, next_alert_at=at(60)), at(60), 2, CFG)
    assert (a.step, a.audience, a.next_alert_at) == (2, "everyone", at(180))


def test_high_step3_at_180_fallback_and_breach():
    a = next_action(esc(step=2, next_alert_at=at(180)), at(180), 2, CFG)
    assert (a.step, a.audience, a.fallback, a.sla_breached, a.next_alert_at) == (3, "everyone", True, True, at(300))


def test_high_realerts_every_120_after_step3():
    a = next_action(esc(step=3, next_alert_at=at(300), fallback_shown_at=at(180)), at(300), 2, CFG)
    assert (a.step, a.audience, a.fallback, a.next_alert_at) == (4, "everyone", False, at(420))


def test_late_sweep_catches_up_in_one_action():
    a = next_action(esc(step=1, next_alert_at=at(60)), at(200), 2, CFG)
    assert (a.step, a.fallback, a.sla_breached) == (3, True, True)


def test_high_expires_at_1800():
    a = next_action(esc(step=14, next_alert_at=at(1800), fallback_shown_at=at(180)), at(1800), 2, CFG)
    assert a.expire is True and a.next_alert_at is None


def test_no_on_call_at_0_goes_to_step2_with_fallback():
    a = next_action(esc(), at(0), on_call_count=0, cfg=CFG)
    assert (a.step, a.audience, a.fallback, a.sla_breached) == (2, "everyone", True, False)


def test_acked_not_claimed_resumes_at_step2_after_180s_from_ack():
    e = esc(step=1, acked_at=at(30), next_alert_at=at(210))
    a = next_action(e, at(210), 2, CFG)
    assert (a.step, a.audience) == (2, "everyone")


def test_acked_within_window_returns_none():
    assert next_action(esc(step=1, acked_at=at(30), next_alert_at=at(210)), at(100), 2, CFG) is None


def test_not_due_returns_none():
    assert next_action(esc(step=1, next_alert_at=at(60)), at(30), 2, CFG) is None


def test_medium_admin_step_at_15min_no_fallback():
    first = next_action(esc(priority="medium"), at(0), 2, CFG)
    assert (first.step, first.audience, first.next_alert_at) == (1, "on_call", at(900))
    a = next_action(esc(priority="medium", step=1, next_alert_at=at(900)), at(900), 2, CFG)
    assert (a.step, a.audience, a.fallback, a.next_alert_at) == (2, "everyone", False, None)


def test_medium_with_no_one_on_call_alerts_everyone_without_fallback():
    a = next_action(esc(priority="medium"), at(0), 0, CFG)
    assert (a.audience, a.fallback) == ("everyone", False)


def test_low_priority_has_no_ladder():
    assert next_action(esc(priority="low"), at(0), 2, CFG) is None


def test_claimed_or_closed_returns_none():
    assert next_action(esc(status="claimed"), at(0), 2, CFG) is None
    assert next_action(esc(status="closed"), at(0), 2, CFG) is None
