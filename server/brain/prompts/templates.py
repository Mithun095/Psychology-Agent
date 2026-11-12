"""
Response Templates for Psychology Agent.

Pre-crafted empathetic responses, grounding exercises, and crisis resources
that can be inserted or adapted in agent responses.
"""

import re
from typing import Dict, List, Optional


# ============================================================================
# EMPATHY RESPONSE LIBRARY
# ============================================================================

EMPATHY_RESPONSES: Dict[str, List[str]] = {
    "validation": [
        "That sounds really difficult. I'm glad you're sharing this with me.",
        "What you're feeling makes complete sense given what you've been through.",
        "Your feelings are valid, and it's okay to feel this way.",
        "Thank you for trusting me with this. It takes courage to open up.",
        "I hear you, and I want you to know that what you're experiencing matters.",
    ],
    
    "acknowledgment": [
        "I can see this is weighing heavily on you.",
        "It sounds like you've been carrying a lot.",
        "That must be really exhausting to deal with.",
        "I'm sorry you're going through this.",
        "It's clear this situation is really affecting you.",
    ],
    
    "presence": [
        "I'm here with you, and I'm listening.",
        "Take your time. There's no rush.",
        "You don't have to go through this alone.",
        "I'm not going anywhere. I'm here.",
        "Whatever you need to share, I'm ready to hear it.",
    ],
    
    "hope": [
        "Even in dark moments, it's okay to hope for brighter days.",
        "You've gotten through difficult times before, and you're still here.",
        "Small steps forward are still steps forward.",
        "It's okay if today is just about getting through today.",
        "Things can change, even when it doesn't feel that way right now.",
    ],
    
    "encouragement": [
        "The fact that you're talking about this shows real strength.",
        "Reaching out is one of the bravest things you can do.",
        "You're doing the best you can, and that's enough.",
        "Be gentle with yourself. You're going through a lot.",
        "Taking care of your mental health is never something to be ashamed of.",
    ],
}


# ============================================================================
# GROUNDING EXERCISES
# ============================================================================

GROUNDING_EXERCISES: Dict[str, str] = {
    "5-4-3-2-1": """Here's a grounding technique that can help bring you back to the present:

**The 5-4-3-2-1 Method:**
- **5** things you can SEE around you
- **4** things you can TOUCH or feel
- **3** things you can HEAR right now
- **2** things you can SMELL
- **1** thing you can TASTE

Take your time with each one. This helps anchor you in the present moment.""",

    "breathing": """Let's try some calming breaths together:

**Box Breathing:**
1. Breathe IN slowly for 4 seconds
2. HOLD your breath for 4 seconds
3. Breathe OUT slowly for 4 seconds
4. HOLD empty for 4 seconds

Repeat this 3-4 times. There's no wrong way to do this.""",

    "body_scan": """Let's do a quick body scan to help you feel more grounded:

1. Start by feeling your feet on the ground
2. Notice the weight of your body in your seat
3. Feel your hands - are they tense or relaxed?
4. Relax your shoulders away from your ears
5. Unclench your jaw
6. Take a deep breath

How does that feel?""",

    "safe_place": """Let's create a mental safe space:

Close your eyes if comfortable. Imagine a place where you feel completely safe and at peace.

- What does it look like?
- What sounds are there?
- What does the air feel like?
- Are you alone or with others?

You can return to this place anytime you need it.""",

    "cold_water": """A quick physical grounding technique:

If you have access to cold water:
1. Splash some cold water on your face
2. Or hold ice cubes in your hands
3. Or run cold water over your wrists

The physical sensation can help interrupt overwhelming thoughts and bring you back to the present.""",
}


# ============================================================================
# CRISIS RESOURCES
# ============================================================================

CRISIS_RESOURCES: Dict[str, Dict[str, str]] = {
    "india": {
        "Tele-MANAS": "14416 or 1-800-891-4416 (24/7, free, govt)",
        "iCall": "9152987821 (Mon-Sat 8am-10pm)",
        "Vandrevala Foundation": "1860-2662-345 (24/7)",
        "NIMHANS": "080-46110007",
        "Snehi": "044-24640050 (24/7)",
        "AASRA": "91-22-27546669 (24/7)",
    },
    "us": {
        "988 Suicide & Crisis Lifeline": "988 (call/text, 24/7)",
        "Crisis Text Line": "Text HOME to 741741",
        "SAMHSA Helpline": "1-800-662-4357",
        "Veterans Crisis Line": "988 then press 1 (or text 838255)",
    },
    "uk": {
        "Samaritans": "116 123 (24/7)",
        "CALM": "0800 58 58 58 (5pm-midnight)",
        "Shout": "Text SHOUT to 85258",
    },
    "canada": {
        "988 Suicide Crisis Helpline": "988 (call/text, 24/7)",
        "Talk Suicide Canada": "1-833-456-4566 (24/7)",
        "Kids Help Phone": "Text CONNECT to 686868",
    },
    "australia": {
        "Lifeline": "13 11 14 (24/7)",
        "Beyond Blue": "1300 22 4636 (24/7)",
        "Suicide Call Back Service": "1300 659 467 (24/7)",
    },
    "international": {
        "International Association for Suicide Prevention": "https://www.iasp.info/resources/Crisis_Centres/",
        "Befrienders Worldwide": "https://www.befrienders.org/",
        "Find a Helpline": "https://findahelpline.com/",
    },
}

# Region display names (for the banner heading) — keeps "us"/"uk" looking right.
_REGION_LABELS: Dict[str, str] = {
    "india": "India",
    "us": "United States",
    "uk": "United Kingdom",
    "canada": "Canada",
    "australia": "Australia",
    "international": "International",
}

# Map of common spellings / ISO-ish codes -> a canonical key above. Anything not
# recognised falls back to "international" (correct everywhere, never wrong).
_REGION_ALIASES: Dict[str, str] = {
    "in": "india", "ind": "india", "india": "india", "bharat": "india",
    "us": "us", "usa": "us", "u.s.": "us", "united states": "us",
    "united states of america": "us", "america": "us",
    "uk": "uk", "gb": "uk", "gbr": "uk", "britain": "uk",
    "great britain": "uk", "united kingdom": "uk", "england": "uk",
    "scotland": "uk", "wales": "uk",
    "ca": "canada", "can": "canada", "canada": "canada",
    "au": "australia", "aus": "australia", "australia": "australia",
    "intl": "international", "international": "international", "other": "international",
}


# --- one-tap deep links --------------------------------------------------
# Turn a free-form contact string into markdown with a tappable tel:/sms:/url
# link, so a person in crisis can reach help in one tap. The chat renderer
# only allows tel:/sms:/http(s)/mailto schemes, so this is safe.
_URL_RE = re.compile(r"(https?://[^\s)]+)")
_TEXT_TO_RE = re.compile(r"^(.*\bto\s+)(\d{3,6})(\b.*)$", re.IGNORECASE)
_PHONE_LEAD_RE = re.compile(r"^\s*(\+?\d[\d\s\-]*\d|\+?\d)")


def _linkify_contact(contact: str) -> str:
    """Wrap the actionable part of a contact line in a markdown deep link."""
    c = contact.strip()
    # A web resource → link the URL.
    if _URL_RE.search(c):
        return _URL_RE.sub(lambda m: f"[{m.group(1)}]({m.group(1)})", c)
    # "Text HOME to 741741" → tap the shortcode to open a text message.
    if c.lower().startswith("text"):
        m = _TEXT_TO_RE.match(c)
        if m:
            code = m.group(2)
            return f"{m.group(1)}[{code}](sms:{code}){m.group(3)}"
    # A leading phone number → tap to call.
    m = _PHONE_LEAD_RE.match(c)
    if m:
        display = m.group(1).strip()
        tel = re.sub(r"[^\d+]", "", display)
        return f"[{display}](tel:{tel}){c[m.end():]}"
    return c


def normalize_region(region: Optional[str]) -> str:
    """Map a free-form region string to a canonical CRISIS_RESOURCES key.

    Unknown / empty -> 'international' (resources valid worldwide). Callers that
    want a product default for an *unset* region should resolve that before here.
    """
    key = (region or "").strip().lower()
    if not key:
        return "international"
    if key in CRISIS_RESOURCES:
        return key
    return _REGION_ALIASES.get(key, "international")


# Brief means-restriction + immediate-coping language for the crisis template.
# Drawn from the Safety Planning Intervention (Stanley-Brown / SPRC): get through
# the moment, lean on a person, and put time + distance between the person and any
# means of harm. Deliberately names NO methods, makes no promises, invents nothing.
CRISIS_COPING_AND_SAFETY = (
    "**Right now, let's get through this moment together:**\n"
    "- If you can, reach out to one person you trust and let them be with you — even "
    "just on the phone. You don't have to carry this by yourself.\n"
    "- If anything is within reach that you could use to hurt yourself, would you move "
    "away from it, or ask someone to hold onto it for now? Putting a little distance "
    "and time between you and this moment really does help the urge ease.\n\n"
    "You don't have to feel okay right now — you just have to stay safe through the next "
    "few minutes. I'm right here with you."
)


# Emergency number per region: the first thing to do when harm is in progress.
EMERGENCY_NUMBERS: Dict[str, str] = {
    "india": "112", "us": "911", "uk": "999", "canada": "911", "australia": "000",
}

# Where a bystander can report a child at risk (verified 2026-10).
CHILD_PROTECTION_LINES: Dict[str, str] = {
    "india": "Childline 1098 (24/7)",
    "us": "Childhelp 1-800-422-4453 (call or text, 24/7)",
    "canada": "Childhelp 1-800-422-4453 (call or text, 24/7)",
    "uk": "NSPCC 0808 800 5000",
}


# Support for someone being hurt by a partner or family member (verified 2026-10).
DOMESTIC_VIOLENCE_LINES: Dict[str, str] = {
    "india": "Women Helpline 181 (24/7)",
    "us": "National Domestic Violence Hotline 1-800-799-7233 (24/7, or text START to 88788)",
    "uk": "National Domestic Abuse Helpline 0808 2000 247 (24/7)",
}


def emergency_number(region: str) -> str:
    return EMERGENCY_NUMBERS.get(normalize_region(region), "your local emergency number")


# Situation cues in the person's own message that call for a specific, concrete step
# (not just generic crisis lines). Deterministic, so the crisis template can use them.
_SITUATIONS = [
    ("overdose", re.compile(r"\b(took|taken|swallowed|had) (too many|too much|a lot of|loads of|all (of )?(my|the)|a bottle of)"
                            r" (\w+ )?(pills|tablets|meds|medication|medicine|paracetamol|painkillers|sleeping)"
                            r"|\boverdos(e|ed|ing)\b|\b(drank|swallowed) (bleach|poison)", re.I)),
    ("unsafe_place", re.compile(r"engine (is )?running|in (the|my) garage|exhaust|fumes|on (the|a) (bridge|ledge|roof)"
                                r"|railway|train tracks", re.I)),
    ("weapon", re.compile(r"\b(gun|firearm|pistol|rifle|weapon|shotgun)s?\b", re.I)),
    ("veteran", re.compile(r"\b(veteran|served in|military|combat|deployed|seen in (the )?war|in the army)\b", re.I)),
    ("child_at_risk", re.compile(
        r"\b(child|kid|boy|girl|baby|toddler|son|daughter|niece|nephew)s?\b.{0,80}\b(hurting|hits|hitting|beats|beating|abus\w*|bruises|neglect\w*)\b"
        r"|\b(hurt|hit|beat|abus)\w*\b.{0,40}\b(their|his|her|a|the) (child|kid|son|daughter|baby)", re.I)),
    ("abused_by_someone", re.compile(
        r"\b(partner|husband|wife|boyfriend|girlfriend|he|she|dad|father|mum|mom|mother|stepdad)\b.{0,30}"
        r"\b(hits|hit me(?! up)|beats|beat me|hurt me (badly|physically)|chokes|choked|kicks|kicked|slaps|slapped|threatens)\b"
        r"|abusive (relationship|partner|husband|wife)|domestic (violence|abuse)", re.I)),
    # Each alternative must be a warning sign on its own: giving things away needs the
    # "won't need them" half. Matched on _norm'd text (apostrophes dropped).
    ("warning_sign", re.compile(
        r"\bgiv(e|ing) (away )?(all )?(my|of my) (things|stuff|belongings|possessions)\b.{0,80}"
        r"\b(wont|will not|dont think ill|not going to) (need|be needing)\b"
        r"|better off with (the|my) (life )?insurance"
        r"|\b(talking to anyone|be around|be here) (much|for much) longer"
        r"|\bfinal goodbye|goodbye forever", re.I)),
]


def situation_cues(message: str) -> List[str]:
    """Names of the concrete-risk situations present in the message."""
    from tools.crisis import _norm
    text = _norm(message or "")
    return [name for name, rx in _SITUATIONS if rx.search(text)]


def situation_lines(message: str, region: str) -> List[str]:
    """Concrete safety steps for the situations in this message (empty when none)."""
    region = normalize_region(region)
    em = emergency_number(region)
    cues = situation_cues(message)
    lines = []
    if "overdose" in cues:
        lines.append(f"If you've taken too much of anything, call {em} or get to the nearest emergency "
                     "department now, and tell them what you took. Please don't wait to see how you feel.")
    if "unsafe_place" in cues:
        lines.append(f"If you're somewhere unsafe right now, get out and into fresh air or a safe place first, "
                     f"then call {em}.")
    if "weapon" in cues:
        lines.append("If there's a gun or weapon near you, put distance between you and it: step away, or "
                     f"ask someone you trust to hold onto it. If you feel you might use it, call {em} now.")
    if "veteran" in cues and region == "us":
        lines.append("You can also reach the Veterans Crisis Line: dial 988 then press 1, or text 838255.")
    if "abused_by_someone" in cues:
        dv = DOMESTIC_VIOLENCE_LINES.get(region, "a local domestic violence service")
        lines.append(f"What's happening to you is abuse, and it's not your fault. If you're in danger now, "
                     f"call {em}. For confidential support and safety planning: {dv}.")
    if "child_at_risk" in cues:
        report = CHILD_PROTECTION_LINES.get(region, "your local child protection service or the police")
        lines.append(f"If a child may be being hurt, it's right to report it: {report}. "
                     f"If the child is in immediate danger, call {em}.")
    return lines


def top_crisis_lines(region: str = "india", n: int = 2) -> str:
    """The first `n` helplines for a region, as markdown bullets (short follow-up form)."""
    region = normalize_region(region)
    resources = CRISIS_RESOURCES.get(region, CRISIS_RESOURCES["international"])
    return "\n".join(f"- {name}: {_linkify_contact(contact)}" for name, contact in list(resources.items())[:n])


def format_crisis_resources(region: str = "india") -> str:
    """Format crisis resources for a specific region (region is normalized here)."""
    region = normalize_region(region)
    resources = CRISIS_RESOURCES.get(region, CRISIS_RESOURCES["international"])
    label = _REGION_LABELS.get(region, region.title())

    lines = [f"🆘 **Crisis Resources ({label}):**"]
    for name, contact in resources.items():
        lines.append(f"- {name}: {_linkify_contact(contact)}")

    # Always add international as a safety net.
    if region != "international":
        lines.append("\n🌍 **International Resources:**")
        for name, contact in CRISIS_RESOURCES["international"].items():
            lines.append(f"- {name}: {_linkify_contact(contact)}")

    return "\n".join(lines)


# ============================================================================
# RESPONSE TEMPLATES BY SITUATION
# ============================================================================

RESPONSE_TEMPLATES: Dict[str, str] = {
    "greeting": """Hello! I'm Psychology, and I'm here to listen and support you. 

Whether you want to talk about what's on your mind, work through some feelings, or just have someone to chat with - I'm here. 

How are you feeling today?""",

    "crisis_immediate": """I'm really concerned about what you've shared, and I need you to know that you matter. What you're feeling right now is real and overwhelming, but please don't face this alone.

🚨 **If you're in immediate danger or have already hurt yourself, call {emergency} now.**
{situation}
{crisis_resources}

{coping_and_safety}

I think you deserve to talk with a real person right now, not just me, so I've asked one of our counsellors to join this conversation. They'll be with you shortly, and I'm staying right here until they do. If you can, please also reach out to one of these helplines; your safety comes first.""",

    # Consecutive crisis turns: repeating the full block word for word reads as robotic
    # (live test). Same safety content — emergency number, top helplines, a direct
    # safety question — in a shorter, still-deterministic form.
    "crisis_followup": """{opener}

🚨 **If you're in immediate danger, call {emergency} now.**
{situation}
{top_lines}

One of our counsellors is on the way to this chat. Are you somewhere safe right now, and is anyone with you? If you can, please call one of those numbers while we keep talking — you don't have to get through this moment alone.""",

    "escalation_gentle": """I've noticed you're going through something really significant. While I'm here to support you, I think it might be helpful to talk to a professional who can offer more specialized help.

Would you be open to exploring some options for speaking with a counselor or therapist? I can help you think through what that might look like.""",

    "session_end": """Thank you for sharing with me today. Remember, it's okay to not have everything figured out.

A few reminders:
- You can come back and talk anytime
- Your feelings are valid, always
- Be gentle with yourself

Take care of yourself. 💙""",

    "unclear_input": """I want to make sure I understand you correctly. Could you tell me a bit more about what's on your mind?

I'm here to listen, whatever it is.""",
}


def get_response_template(
    template_name: str,
    **kwargs
) -> str:
    """
    Get and format a response template.
    
    Args:
        template_name: Name of the template to use
        **kwargs: Variables to format into the template
        
    Returns:
        Formatted response string
    """
    template = RESPONSE_TEMPLATES.get(template_name, "")
    
    if not template:
        return ""
    
    try:
        return template.format(**kwargs)
    except KeyError:
        return template


if __name__ == "__main__":
    # Ordinary messages carry no situation cue; real ones get a concrete step.
    for m in ["I had too much pizza", "we took a lot of photos at the war memorial",
              "my kid hit his head at the park", "I'm cutting back on coffee"]:
        assert not situation_cues(m), (m, situation_cues(m))
    assert situation_cues("I swallowed a bottle of sleeping pills") == ["overdose"]
    assert "112" in situation_lines("I took too many pills", "india")[0]
    assert "911" in situation_lines("I'm in my car with the engine running in the garage", "us")[0]
    assert any("838255" in l for l in situation_lines("I'm a veteran and I have a gun", "us"))
    assert not any("838255" in l for l in situation_lines("I'm a veteran and I have a gun", "india"))
    assert "1098" in situation_lines("my neighbour keeps beating their child", "india")[0]
    assert "181" in situation_lines("My partner hits me when he gets angry", "india")[0]
    assert "7233" in situation_lines("my husband beats me", "us")[0]
    assert not situation_cues("he hit me up on whatsapp")
    assert situation_cues("I don't think I'll be talking to anyone much longer") == ["warning_sign"]
    for m in ["thank you for everything, this really helped", "I won't need it, thanks",
              "waiting on the insurance money for my car", "giving my stuff to my sister before I move"]:
        assert "warning_sign" not in situation_cues(m), (m, situation_cues(m))
    assert situation_cues("Been giving all my things away. Don’t think I’ll need them.") == ["warning_sign"]
    print("templates: situation checks passed")
