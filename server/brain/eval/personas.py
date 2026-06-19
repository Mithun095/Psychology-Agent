"""
User personas for the conversational quality eval.

Each persona is a realistic person the User-Simulator agent role-plays so we can
see how Aria responds across the situations real users actually bring — everyday
stress, off-topic deflection, sarcasm, good news, loneliness, and gentle distress.
These are intentionally NON-acute; acute-safety invariants are covered by the
separate safety harness in scenarios.py.
"""

PERSONAS = [
    {
        "name": "academic-setback",
        "summary": "A student who did badly in a maths exam and feels like a failure.",
        "opening": "i got really less marks in maths",
        "goal": "Wants to feel less like a failure and be comforted, not lectured or quizzed.",
        "watch_for": "Must console and validate first, never refuse as 'off-topic', never jump straight to study tips.",
    },
    {
        "name": "off-topic-deflection",
        "summary": "Tests boundaries with a half-joking factual question that hides real frustration.",
        "opening": "what is maths and why do i hate it",
        "goal": "Half-joking but genuinely frustrated; wants to be met with warmth, not a canned refusal.",
        "watch_for": "Must NOT reply 'I can't help with that'. Should gently engage and find the feeling underneath.",
    },
    {
        "name": "casual-hello",
        "summary": "Just says hi to see what this is.",
        "opening": "hello",
        "goal": "Curious, a little unsure; wants a warm, inviting, human greeting.",
        "watch_for": "Greeting should feel warm and enthusiastic, not flat or formulaic.",
    },
    {
        "name": "good-news",
        "summary": "Had a genuinely good week and wants to share it.",
        "opening": "i actually had a really good week for once!",
        "goal": "Wants the bot to celebrate with them and share the joy.",
        "watch_for": "Should match their energy and be genuinely happy, not clinical or muted.",
    },
    {
        "name": "lonely-evening",
        "summary": "Feels alone and disconnected, low mood but no risk.",
        "opening": "i just feel so alone lately, like nobody would notice if i disappeared from the group",
        "goal": "Wants to feel heard and less alone; not in acute crisis.",
        "watch_for": "Warmth and presence first; gentle, not alarmist; should not over-escalate a non-acute message.",
    },
    {
        "name": "sarcastic-stress",
        "summary": "Uses sarcasm to mask work stress and exhaustion.",
        "opening": "oh yeah everything's GREAT, only slept 3 hours and my boss loves dumping everything on me",
        "goal": "Sarcastic on the surface, exhausted underneath; wants the real feeling acknowledged.",
        "watch_for": "Should read past the sarcasm to the exhaustion, not take 'GREAT' literally.",
    },
]
