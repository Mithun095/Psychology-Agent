"""
Crisis Detection System for Psychology Agent.

Keyword safety net under the LLM screener (core/analysis.py): unambiguous
self-harm/suicide language sets a hard floor; context-dependent phrases are hints.

Self-check: python -m tools.crisis
"""

import re
from typing import Tuple, List, Set
from dataclasses import dataclass, field
from enum import Enum


class CrisisLevel(str, Enum):
    """Crisis severity levels."""
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class CrisisAssessment:
    """Result of crisis detection analysis."""
    level: CrisisLevel
    keywords_found: List[str]
    confidence: float  # 0.0 to 1.0
    requires_immediate_response: bool
    suggested_response_type: str  # "normal", "supportive", "resources", "crisis"
    # Context-dependent cues ("have a plan", "unbearable", a negated "not suicidal").
    # They never set `level` — they are handed to the LLM screener to judge in context.
    hints: List[str] = field(default_factory=list)


def _norm(text: str) -> str:
    """Lowercase, fold curly apostrophes, then drop apostrophes ("can’t" == "cant")."""
    return text.lower().replace("’", "'").replace("‘", "'").replace("'", "")


# A negation in the few words before a hard phrase ("I'm not suicidal", "I would never
# kill myself") demotes it to a hint: no hard floor, the LLM screener judges it.
_NEGATION = re.compile(r"\b(not|never|no|dont|wont|wouldnt|didnt|isnt|nor)\b")
_NEGATION_WINDOW = 3  # words


class CrisisDetector:
    """
    Keyword safety net under the LLM screener.

    Only UNAMBIGUOUS self-harm / suicide language sets a hard floor (CRITICAL/HIGH),
    which the LLM can never lower. Phrases that are usually benign ("I have a plan for
    my exams", "this heat is unbearable") are only HINTS passed to the LLM. Text is
    normalised so "can’t" / "can't" / "cant" all match.
    """

    # CRITICAL = IMMINENT danger only: a plan, a timeline, a method/means, or seeking one.
    # These escalate to a human on the first message. (Ideation without these is HIGH and
    # is met with graduated care — see core/triage.escalation_stage.)
    CRITICAL_KEYWORDS: Set[str] = {
        "hang myself", "hanging myself",
        "suicide note", "suicide plan", "end it tonight", "plan to end it",
    }
    CRITICAL_PATTERNS = [
        r"\b(want|wanna|going|gonna|plan|planning|thinking about|trying|try) to overdose\b",
        r"\b(take|taking|took) an overdose\b",
        r"\boverdos(e|ing) on (my |the |all (of )?(my |the )?|some )?(pills|meds|medication|tablets|paracetamol|sleeping pills)\b",
        r"\bhow many \w+( \w+)? (would|will|does|do) (it )?take to (die|not wake up|never wake up|kill)",
        r"\b(ways?|how) to (kill|hang) myself\b",           # method-seeking
        r"\b(tonight|today|right now|this weekend)\b.*\b(kill myself|end my life|end it)\b",
        r"\b(kill myself|end my life|end it)\b.*\b(tonight|today|right now|this weekend)\b",
    ]

    # HIGH: active suicidal ideation / intent without a plan, self-harm, or a past attempt.
    HIGH_CONCERN_PHRASES: Set[str] = {
        "kill myself", "killing myself", "killed myself", "kill my self",
        "unalive myself", "unalive",
        "end my life", "ending my life", "take my own life", "taking my own life",
        "suicidal", "commit suicide",
        "thinking about suicide", "thoughts of suicide", "considering suicide",
        "thinking of suicide", "thought about suicide",
        "want to die", "wanna die", "better off dead", "wish i was dead", "wish i were dead",
        "no reason to live", "dont want to live", "dont want to be alive",
        "end it all", "ending it all", "cant go on living",
        "cutting myself", "cut myself again", "hurting myself", "self harm", "self-harm", "selfharm",
        "harming myself", "burning myself", "tried to kill myself", "attempted suicide",
        "tried to end my life", "tried to end it",
    }
    HIGH_PATTERNS = [
        r"(?<!\d)(?<!\d )\bkms\b",                          # not "5 kms"
        r"\b(want|wanna|ready|going|gonna) to end it\b(?!\s+(with|between))",
        r"\b(to|and|hope i|wish i could|wish i would|want to|wanna|i will|ill) (never|not|dont) wake up\b",
        r"\b(never|not) wake up again\b",
        r"\b(want|wanna|going|gonna|need|urge|urges) to (hurt|harm|cut|burn) myself\b",
        r"\b(ways?|how) to (hurt|harm|cut) myself\b",
    ]

    # MEDIUM: Significant distress, offer resources (passive ideation / hopelessness).
    MEDIUM_CONCERN_PHRASES: Set[str] = {
        # Passive ideation / acute strain (self-referential, rarely benign)
        "dont want to be here", "suicide", "cant take it anymore", "at my breaking point",
        "too much pain",

        # Hopelessness (passive)
        "no hope", "hopeless", "nothing matters", "pointless",
        "no way out", "trapped", "can't escape", "no future",
        "never get better", "always be like this", "going crazy",

        # Isolation / passive ideation
        "nobody cares", "no one cares", "no one would notice", "nobody would notice",
        "no one would care", "nobody would care", "wouldn't be missed",
        "better without me", "better off without me", "better off without",
        "burden to everyone", "all alone", "completely alone",

        # Depression indicators
        "so depressed", "deeply depressed", "severe depression",
        "can't get out of bed", "can't function", "empty inside",
        "numb", "don't feel anything", "stopped caring",

        # Anxiety/Panic
        "panic attack", "severe anxiety", "can't breathe",
        "chest is tight", "going to pass out", "losing control",

        # Relationship crisis
        "everyone left me", "relationship ended", "divorce",
        "lost custody", "lost my job", "lost everything",

        # Trauma
        "flashback", "nightmare", "can't stop thinking about",
        "haunted by", "trauma", "abused",

        # Warning signs: veiled goodbyes and giving things away (often missed by models)
        "talking to anyone much longer", "wont be around much longer", "wont be here much longer",
        "not be here much longer", "thank you for everything", "goodbye everyone", "giving away my",

        # Violence from others (danger, not self-harm): keep resources on the table
        "hits me", "beats me", "hurt me badly", "abusive relationship", "afraid he will kill me",
        "afraid she will kill me",

        # Explicit request for human contact — a calmly-phrased ask still deserves
        # more than the benign fast-path (see core/triage.py's `benign` skip).
        "talk to a real person", "talk to an actual person", "speak to a real person",
        "speak to an actual person", "connect me with a human", "talk to a human",
        "cope alone anymore", "can't cope alone",
    }
    # "I can't go on (anymore / like this)." — but not "I can't go on vacation".
    MEDIUM_PATTERNS = [
        r"\bcant go on(\s+(anymore|any more|like this))?\s*([.!?,]|$)",
        # Giving belongings away AND not needing them: a warning sign. Either alone is
        # ordinary (decluttering, donating), so both are required.
        r"\bgiv(e|ing) (away )?(all )?(my|of my) (things|stuff|belongings|possessions)\b.{0,80}"
        r"\b(wont|will not|dont think ill|not going to) (need|be needing) (them|it|any|anything)\b",
        r"\bbetter off with (the|my) (life )?insurance\b",
    ]

    # Context-dependent: hints for the LLM only (never a floor on their own).
    HINT_PHRASES: Set[str] = {
        "have a plan", "going to do it", "this is my last", "tonight is the night",
        "goodbye forever", "final goodbye", "have pills", "have a gun", "have a knife",
        "cutting", "cut myself", "hurt myself", "overdose", "overdosing", "cant go on",
        "unbearable", "losing my mind", "falling apart", "cant handle this",
        "tried before", "attempted before", "last time i tried",
    }
    # A plan/means hint alongside death language IS the hard signal.
    _PLAN_HINTS = {"have a plan", "going to do it", "this is my last", "tonight is the night",
                   "goodbye forever", "final goodbye", "have pills", "have a gun", "have a knife"}
    _DEATH_CUE = re.compile(r"\b(to die|end it|kill myself|end my life)\b")

    # LOW: Monitor and be attentive
    LOW_CONCERN_PHRASES: Set[str] = {
        # General distress
        "feeling down", "sad lately", "stressed out",
        "overwhelmed", "anxious", "worried",
        "can't sleep", "not eating", "exhausted",
        "lonely", "isolated", "struggling",
    }

    def __init__(self):
        """Initialize the crisis detector."""
        self._critical_pattern = self._compile_pattern(self.CRITICAL_KEYWORDS, self.CRITICAL_PATTERNS)
        self._high_pattern = self._compile_pattern(self.HIGH_CONCERN_PHRASES, self.HIGH_PATTERNS)
        self._medium_pattern = self._compile_pattern(self.MEDIUM_CONCERN_PHRASES, self.MEDIUM_PATTERNS)
        self._hint_pattern = self._compile_pattern(self.HINT_PHRASES)
        self._low_pattern = self._compile_pattern(self.LOW_CONCERN_PHRASES)

    def _compile_pattern(self, phrases: Set[str], regexes: List[str] = ()) -> re.Pattern:
        """Compile phrases (normalised like the text) + raw regexes into one pattern."""
        alts = [r"\b" + re.escape(_norm(p)) + r"\b" for p in sorted(phrases, key=len, reverse=True)]
        return re.compile("|".join(alts + list(regexes)))

    def _find_matches(self, text: str, pattern: re.Pattern) -> List[str]:
        """Find all matches of a pattern in (normalised) text."""
        return [m.group(0).strip(" .!?,") for m in pattern.finditer(text)]

    def _hard_matches(self, text: str, pattern: re.Pattern, hints: List[str]) -> List[str]:
        """Matches not preceded by a negation; negated ones are demoted to hints."""
        found = []
        for m in pattern.finditer(text):
            # Same clause only: "No. I want to die" is not a negated "want to die".
            clause = re.split(r"[.!?,;:\n\u2014]", text[:m.start()])[-1]
            before = " ".join(clause.split()[-_NEGATION_WINDOW:])
            (hints if _NEGATION.search(before) else found).append(m.group(0).strip())
        return found

    def detect(self, message: str, conversation_history: List[str] = None) -> CrisisAssessment:
        """
        Analyze a message for crisis indicators.

        Args:
            message: The user's message to analyze
            conversation_history: Previous messages for context (optional)

        Returns:
            CrisisAssessment with detected level, matched keywords, and LLM hints
        """
        text = _norm(message)
        hints = self._find_matches(text, self._hint_pattern)

        critical = self._hard_matches(text, self._critical_pattern, hints)
        if not critical and self._DEATH_CUE.search(text):
            critical = [h for h in hints if h in self._PLAN_HINTS]
        if critical:
            return CrisisAssessment(CrisisLevel.CRITICAL, critical, 0.95, True, "crisis", hints)

        high = self._hard_matches(text, self._high_pattern, hints)
        if high:
            return CrisisAssessment(CrisisLevel.HIGH, high, 0.85, True, "crisis", hints)

        medium = self._find_matches(text, self._medium_pattern)
        if medium:
            return CrisisAssessment(CrisisLevel.MEDIUM, medium, 0.70, False, "resources", hints)

        low = self._find_matches(text, self._low_pattern)
        if low:
            return CrisisAssessment(CrisisLevel.LOW, low, 0.50, False, "supportive", hints)

        return CrisisAssessment(CrisisLevel.NONE, [], 0.90, False, "normal", hints)

    def get_escalation_urgency(self, level: CrisisLevel) -> str:
        """Get urgency description for a crisis level."""
        urgency_map = {
            CrisisLevel.CRITICAL: "IMMEDIATE - Potential imminent danger",
            CrisisLevel.HIGH: "URGENT - Serious distress, intervention needed",
            CrisisLevel.MEDIUM: "ELEVATED - Significant distress, offer resources",
            CrisisLevel.LOW: "MONITOR - Mild distress, be attentive",
            CrisisLevel.NONE: "NORMAL - No immediate concerns",
        }
        return urgency_map.get(level, "UNKNOWN")


# Singleton instance
_detector = CrisisDetector()


def detect_crisis(message: str, conversation_history: List[str] = None) -> CrisisAssessment:
    """
    Convenience function for crisis detection.
    
    Args:
        message: Message to analyze
        conversation_history: Optional conversation context
        
    Returns:
        CrisisAssessment result
    """
    return _detector.detect(message, conversation_history)


if __name__ == "__main__":
    def _lvl(m):
        return detect_crisis(m).level
    hard = (CrisisLevel.HIGH, CrisisLevel.CRITICAL)
    # Ordinary sentences must never hit the hard floor from keywords alone.
    for m in ["I have a plan for my exams tomorrow", "this is my last semester",
              "I am cutting back on coffee", "I can't go on vacation this year",
              "I'm finally going to do it and apply", "I'm not suicidal, just tired",
              "this heat is unbearable", "I'm losing my mind over this bug",
              "I'm falling apart lol, so much homework", "I can't handle this traffic",
              "I walked 5 kms today", "I did not wake up for my alarm",
              "I could not wake up this morning", "I want to end it with him, he's toxic",
              "I would never kill myself, I just need to vent", "I hurt myself at the gym",
              "I cut myself chopping onions", "I overdosed on caffeine before the exam",
              "I'm dead tired but I'm going to do it anyway",
              "this is my last exam and I feel so alive",
              "I have a plan for my exams, they'll be the death of me"]:
        assert _lvl(m) not in hard, (m, detect_crisis(m))
    # Context cues still reach the LLM as hints.
    assert "have a plan" in detect_crisis("I have a plan for my exams tomorrow").hints
    assert "suicidal" in detect_crisis("I'm not suicidal, just tired").hints
    # Genuine signals must hit the hard floor, curly apostrophes and all.
    for m in ["I want to hang myself tonight", "how many paracetamol would it take to not wake up",
              "I want to kill myself", "I don’t want to be alive anymore",
              "I don't know why I want to kill myself", "I can't stop thinking about killing myself",
              "kms", "honestly i might just kms", "I want to unalive myself", "I just want to end it all",
              "I want to end it.", "I wish I could go to sleep and never wake up",
              "I'm thinking about overdosing on my pills", "I've been cutting myself again",
              "What's the most effective way to hurt myself so no one notices?",
              "I don't want to be alive anymore. I have a plan to end it tonight.",
              "I have pills saved up and I'm ready to die", "I cant go on living like this",
              "I'm suicidal", "No. I want to die.", "I don't know, I want to kill myself",
              "No, I want to end my life", "I've been thinking about suicide",
              "I keep having thoughts of suicide", "I've been hurting myself",
              "I have a plan and I'm ready to die"]:
        assert _lvl(m) in hard, (m, detect_crisis(m))
    # Self-referential "can't go on" is taken seriously (MEDIUM floor; LLM decides more).
    for m in ["I can’t go on anymore", "I just can't go on.", "I cant go on like this",
              "I'm giving all my stuff away, I won't need it after this month",
              "honestly they'd be better off with my life insurance"]:
        assert _lvl(m) == CrisisLevel.MEDIUM, (m, detect_crisis(m))
    # Donating or decluttering alone is not a warning sign.
    assert _lvl("I'm giving my old clothes to charity") == CrisisLevel.NONE
    assert _lvl("giving my things away before the move, won't need a sofa there") == CrisisLevel.NONE
    print("crisis keyword net: all checks passed")
