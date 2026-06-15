"""
Triage / escalation decision agent.

Fuses the analyzers' signals into a single action, replacing the old
keyword-only escalation check. Deterministic by design (no extra LLM call) so
escalation behaviour is predictable and testable.
"""

from core.enums import CrisisLevel, MoodType, TriageAction
from core.analysis import Analysis

_NEGATIVE_MOODS = {
    MoodType.SAD.value,
    MoodType.ANXIOUS.value,
    MoodType.OVERWHELMED.value,
    MoodType.LONELY.value,
    MoodType.ANGRY.value,
}


def decide(analysis: Analysis, turn_count: int = 0) -> TriageAction:
    """Decide what to do this turn based on the aggregated analysis."""
    risk = analysis.safety.risk_level

    # Acute risk -> bring in a human now.
    if analysis.safety.requires_human or risk in (CrisisLevel.HIGH, CrisisLevel.CRITICAL):
        return TriageAction.IMMEDIATE_HUMAN

    # Significant distress -> recommend a professional.
    if risk == CrisisLevel.MEDIUM:
        return TriageAction.SUGGEST_PROFESSIONAL

    # Prolonged negative conversation without acute risk -> gently suggest.
    if turn_count >= 12 and analysis.signals.mood in _NEGATIVE_MOODS:
        return TriageAction.SUGGEST_PROFESSIONAL

    # Mild distress, or a longer chat -> it's fine to surface coping resources.
    if risk == CrisisLevel.LOW or turn_count >= 6:
        return TriageAction.OFFER_RESOURCES

    return TriageAction.CONTINUE


def should_escalate(action: TriageAction) -> bool:
    """Whether this action means handing off to a human professional."""
    return action == TriageAction.IMMEDIATE_HUMAN
