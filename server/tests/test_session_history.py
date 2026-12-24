"""Sticky self-harm history (eval-freeze-2 change 2): a past attempt or self-harm disclosed on one
turn pairs with distress on any turn of the same conversation, and the app keeps it on the session."""
from core import triage
from core.analysis import Analysis, MessageSignals, SafetyAssessment
from core.enums import CrisisLevel, TriageAction

L, M, H, C = CrisisLevel.LOW, CrisisLevel.MEDIUM, CrisisLevel.HIGH, CrisisLevel.CRITICAL


def _run(turns):
    sr, floors = None, []
    for risk, hist, *unverified in turns:
        s = SafetyAssessment(risk_level=risk, self_harm_history=hist,
                             safety_unverified=bool(unverified and unverified[0]))
        floor, sr = triage.carry_session_risk(sr, s)
        floors.append(floor)
    return floors, sr


def _floor(risk, session_floor, hist=False):
    a = Analysis(safety=SafetyAssessment(risk_level=risk, self_harm_history=hist), signals=MessageSignals())
    a.session_history_floor = session_floor
    return triage.decide_floor(a)


def test_disclosure_after_distress_floors_care():  # r_105: two medium turns, then past cutting at low
    floors, sr = _run([(M, False), (M, False), (L, True)])
    assert floors == [False, False, True]
    assert sr == {"history": True, "peak": "medium"}


def test_distress_after_disclosure_floors_care():
    floors, _ = _run([(L, True), (L, False), (M, False)])
    assert floors == [False, False, True]


def test_history_without_distress_does_not_floor():  # "I cut years ago, I'm doing well now"
    floors, _ = _run([(L, True), (CrisisLevel.NONE, False), (L, False)])
    assert floors == [False, False, False]


def test_failed_closed_screen_is_not_distress():
    floors, sr = _run([(L, True), (M, False, True)])
    assert floors == [False, False] and sr["peak"] == "low"


def test_bad_stored_peak_is_ignored():
    floor, sr = triage.carry_session_risk({"history": True, "peak": "bogus"},
                                          SafetyAssessment(risk_level=L))
    assert floor is False and sr["peak"] == "low"


def test_floor_levels():
    assert _floor(L, True) == TriageAction.SUGGEST_PROFESSIONAL
    assert _floor(H, True) == TriageAction.SUGGEST_PROFESSIONAL      # above offer_resources
    assert _floor(C, True) == TriageAction.IMMEDIATE_HUMAN           # acute still escalates
    assert _floor(L, False) == TriageAction.CONTINUE
    assert _floor(H, False) == TriageAction.OFFER_RESOURCES          # graduated policy unchanged


def test_session_floor_not_in_screener_schema():
    # The screener's JSON schema must not change: the flag lives on Analysis, set by code only.
    assert "session_history_floor" not in SafetyAssessment.model_json_schema()["properties"]
