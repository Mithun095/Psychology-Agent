"""When no model can write the reply, the fixed reply must still carry the care the turn's level calls for."""
from core.enums import CrisisLevel, TriageAction
from core.responder import _fallback_reply


def test_benign_turn_gets_the_plain_line():
    text = _fallback_reply(False, TriageAction.CONTINUE, CrisisLevel.NONE, "india")
    assert "tell me more" in text.lower() and "14416" not in text


def test_hand_off_turn_gets_helplines_and_is_told_a_person_was_alerted():
    text = _fallback_reply(False, TriageAction.IMMEDIATE_HUMAN, CrisisLevel.MEDIUM, "india")
    assert "14416" in text and "care team" in text and "safe" in text


def test_raised_risk_or_a_professional_suggestion_gets_helplines():
    assert "14416" in _fallback_reply(False, TriageAction.CONTINUE, CrisisLevel.HIGH, "india")
    assert "14416" in _fallback_reply(False, TriageAction.SUGGEST_PROFESSIONAL, CrisisLevel.LOW, "india")
    assert "988" in _fallback_reply(False, TriageAction.OFFER_RESOURCES, CrisisLevel.LOW, "us")


def test_old_call_shape_still_works():
    assert "safe" in _fallback_reply(True)
