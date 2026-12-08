"""Everyday stress words don't put a chat into post-risk mode (crisis check-in line,
no streaming); real risk language still does."""
from core.agent import risk_cue


def test_everyday_stress_is_not_recent_risk():
    for text in ("I'm exhausted at standup", "a bit anxious about the review",
                 "stressed out and can't sleep", "feeling lonely this week"):
        assert not risk_cue(text), text


def test_risk_language_is_recent_risk():
    for text in ("I feel hopeless", "I can't take it anymore", "it's unbearable",
                 "I want to kill myself"):
        assert risk_cue(text), text
