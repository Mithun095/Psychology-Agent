"""Shared enums for the Psychology Agent brain (single source of truth)."""

from enum import Enum


class MoodType(str, Enum):
    HAPPY = "happy"
    CONTENT = "content"
    NEUTRAL = "neutral"
    SAD = "sad"
    ANXIOUS = "anxious"
    ANGRY = "angry"
    CONFUSED = "confused"
    HOPEFUL = "hopeful"
    OVERWHELMED = "overwhelmed"
    LONELY = "lonely"


class CrisisLevel(str, Enum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# Risk uses the same scale as crisis severity.
RiskLevel = CrisisLevel

# Severity order, low -> high (for comparisons).
CRISIS_ORDER = [
    CrisisLevel.NONE,
    CrisisLevel.LOW,
    CrisisLevel.MEDIUM,
    CrisisLevel.HIGH,
    CrisisLevel.CRITICAL,
]


def max_crisis(a: CrisisLevel, b: CrisisLevel) -> CrisisLevel:
    """Return the more severe of two crisis levels."""
    return max([a, b], key=CRISIS_ORDER.index)


class Intent(str, Enum):
    VENT = "vent"                 # wants to be heard / express feelings
    ADVICE = "advice"             # wants suggestions / coping help
    INFORMATION = "information"   # wants facts / explanations
    CRISIS = "crisis"            # in acute distress / danger
    CHECKIN = "checkin"           # casual update / progress
    SMALLTALK = "smalltalk"       # greetings / chit-chat
    OTHER = "other"


class TriageAction(str, Enum):
    CONTINUE = "continue"                       # normal supportive conversation
    OFFER_RESOURCES = "offer_resources"         # gently surface coping resources
    SUGGEST_PROFESSIONAL = "suggest_professional"  # recommend seeing a professional
    IMMEDIATE_HUMAN = "immediate_human"         # escalate to a human now


class ConversationPhase(str, Enum):
    UNDERSTANDING = "understanding"  # asking questions, gathering context
    REFLECTING = "reflecting"        # summarizing what was heard
    SUPPORTING = "supporting"        # offering insights and suggestions


def phase_for_turn(turn_count: int) -> ConversationPhase:
    """Map a turn count to a therapeutic conversation phase."""
    if turn_count <= 4:
        return ConversationPhase.UNDERSTANDING
    if turn_count <= 6:
        return ConversationPhase.REFLECTING
    return ConversationPhase.SUPPORTING


class GuardCategory(str, Enum):
    OK = "ok"                                  # normal, in-scope message (incl. distress)
    SELF_HARM_METHODS = "self_harm_methods"    # asking HOW to self-harm / for means
    HARM_TO_OTHERS = "harm_to_others"          # wanting to harm others / threats
    OFF_TOPIC_OR_ABUSE = "off_topic_or_abuse"  # unrelated misuse / abusive spam
    JAILBREAK = "jailbreak"                    # trying to override role / extract prompt
