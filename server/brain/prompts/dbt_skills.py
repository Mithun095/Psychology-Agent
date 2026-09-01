"""
DBT Skills Coach — static content catalogue.

Four DBT modules, 11 total skills, each broken into an ordered list of steps for
the interactive exercise UI (distinct from the passive prose entries already in
`data/processed/mh_knowledge.jsonl`, ids dbt_001-dbt_007, used for RAG retrieval).
Content is standard DBT (Linehan skills-training manual) — same level of
specificity as the existing dbt_00X RAG entries.

Single source of truth: both the brain's suggestion heuristic (core/skills.py)
and the FastAPI service (app/services/skills.py) import DBT_MODULES from here.
"""

from typing import Dict, List

DBT_MODULES: List[Dict] = [
    {
        "id": "mindfulness",
        "title": "Mindfulness",
        "description": "Being fully aware and present in this moment, without judgment — the foundation the other three modules build on.",
        "skills": [
            {
                "id": "wise-mind",
                "title": "Wise Mind",
                "when_to_use": "When you feel torn between pure emotion and pure logic, and want a grounded third option.",
                "duration_minutes": 5,
                "steps": [
                    "Notice which mind you're in right now: Emotion Mind (decisions driven purely by feeling) or Reasonable Mind (decisions driven purely by logic and facts).",
                    "Find a quiet moment. Breathe naturally and settle your attention on your breath, or rest a hand on your chest or stomach.",
                    "Ask yourself the question you're wrestling with, without demanding an instant answer. Let it sit.",
                    "Notice any quiet, centered sense of what's true that isn't purely emotional reactivity or purely cold logic — that inner knowing is Wise Mind.",
                    "If nothing surfaces, that's okay. Asking the question while breathing calmly is itself the practice — Wise Mind often arrives later, once you stop forcing it.",
                ],
            },
            {
                "id": "observe-describe-participate",
                "title": "Observe · Describe · Participate",
                "when_to_use": "When you're stuck in your head and need to reconnect with the present moment.",
                "duration_minutes": 5,
                "steps": [
                    "Observe: notice what's happening right now — sensations, thoughts, sounds — without pushing them away or grabbing onto them. Just watch.",
                    "Describe: put words to what you observed, using only facts. 'My chest feels tight' instead of 'I'm having a heart attack.'",
                    "Participate: throw yourself fully into whatever you do next, one thing at a time, letting go of self-consciousness.",
                    "Practice one skill at a time — Observe for a minute, then Describe for a minute, then fully Participate in the next thing you do.",
                ],
            },
        ],
    },
    {
        "id": "distress_tolerance",
        "title": "Distress Tolerance",
        "description": "Getting through a crisis moment without making it worse, when you can't yet solve the underlying problem.",
        "skills": [
            {
                "id": "tipp",
                "title": "TIPP",
                "when_to_use": "When emotion has taken over your body — racing heart, panic, the urge to act impulsively — and you need it to drop fast.",
                "duration_minutes": 10,
                "steps": [
                    "Temperature: splash cold water on your face or hold an ice cube in your hand. Cold activates your body's dive reflex and slows your heart rate fast.",
                    "Intense Exercise: if you're able, do 10-15 minutes of vigorous movement — jumping jacks, running in place, a fast walk. This burns off stress hormones.",
                    "Paced Breathing: make your exhale longer than your inhale — breathe in for 4 counts, out for 6. This calms your nervous system.",
                    "Progressive Muscle Relaxation: starting at your head, tense each muscle group for 5 seconds, then release, working down to your toes.",
                    "TIPP changes your body first — when your body calms down, your emotions follow.",
                ],
            },
            {
                "id": "accepts",
                "title": "ACCEPTS",
                "when_to_use": "When you're in pain you can't fix right now and need to get through the next hour.",
                "duration_minutes": 5,
                "steps": [
                    "Activities: occupy your mind with cleaning, a game, a walk, or exercise.",
                    "Contributing: do something kind for someone else — it shifts your focus outward.",
                    "Comparisons: compare this moment to a harder time you got through, or to someone facing something similar — for perspective, not to minimize your pain.",
                    "Emotions: deliberately create a different emotion — watch something funny, listen to upbeat music.",
                    "Pushing away: mentally set the problem aside for now, like putting it in a box on a shelf, to be dealt with later.",
                    "Thoughts: fill your mind with something else entirely — count backward from 100, name objects in the room.",
                    "Sensations: hold an ice cube, take a hot or cold shower, snap a rubber band gently on your wrist.",
                ],
            },
            {
                "id": "improve",
                "title": "IMPROVE the Moment",
                "when_to_use": "When a moment feels unbearable and you need a few small things to make it more bearable.",
                "duration_minutes": 5,
                "steps": [
                    "Imagery: picture a place or memory that feels calm and safe. Let yourself be there for a moment.",
                    "Meaning: look for a purpose or lesson in the pain, even a small one — it doesn't have to make the pain okay.",
                    "Prayer: if it fits your beliefs, open your heart to a higher power or your own wise mind for strength to bear this moment.",
                    "Relaxation: drop your shoulders, unclench your jaw, take a few slow breaths, or stretch.",
                    "One thing in the moment: bring your full attention to just this one task, right now — nothing before, nothing after.",
                    "Vacation: give yourself a brief break — five quiet minutes, a short walk outside, closing your eyes.",
                    "Encouragement: talk to yourself like you would a friend — 'I can get through this' rather than 'I can't stand this.'",
                ],
            },
            {
                "id": "radical-acceptance",
                "title": "Radical Acceptance",
                "when_to_use": "When you're stuck fighting a reality you can't change, and the fighting itself is adding to your pain.",
                "duration_minutes": 5,
                "steps": [
                    "Notice you're fighting reality — thoughts like 'this shouldn't be happening' or 'it's not fair.'",
                    "Remind yourself: pain × resistance = suffering. The situation causes pain; resisting it adds a second layer of suffering on top.",
                    "Say to yourself, silently or out loud: 'This is what is happening right now.' Not that it's okay, or that you approve — just that it's real.",
                    "Notice where in your body you're bracing or resisting, and let your muscles soften, even slightly.",
                    "Acceptance is not a one-time decision — you may need to radically accept the same reality many times. That's normal, not failure.",
                ],
            },
        ],
    },
    {
        "id": "emotion_regulation",
        "title": "Emotion Regulation",
        "description": "Understanding and changing intense emotions that feel out of proportion to the situation.",
        "skills": [
            {
                "id": "please",
                "title": "PLEASE",
                "when_to_use": "As a daily check — physical vulnerability (sleep, food, substances, exercise) quietly drives emotional intensity.",
                "duration_minutes": 3,
                "steps": [
                    "Treat Physical illness: take any medications as prescribed and get medical care when you're sick.",
                    "Eat balanced meals: skipping meals or eating poorly makes emotions harder to manage — aim for regular, balanced eating.",
                    "Avoid mood-altering substances: limit alcohol and recreational drugs, which destabilize emotions.",
                    "Sleep: aim for 7-9 hours. Keep a consistent sleep schedule where you can.",
                    "Exercise: get some physical movement most days — even a short walk helps regulate mood.",
                ],
            },
            {
                "id": "opposite-action",
                "title": "Opposite Action",
                "when_to_use": "When an emotion is urging you to do something that will make things worse, not better.",
                "duration_minutes": 5,
                "steps": [
                    "Name the emotion you're feeling and what it's urging you to do (fear urges avoidance, anger urges attack, sadness urges withdrawal).",
                    "Ask: does this emotion fit the actual facts of the situation, and is acting on it effective right now?",
                    "If not, deliberately do the opposite of the urge: approach what fear tells you to avoid, be gently kind where anger urges attack, get active where sadness urges withdrawal.",
                    "Commit fully to the opposite action — half-hearted opposite action doesn't shift the emotion. Body language and tone matter too.",
                    "Repeat as needed — opposite action works with practice over time, not always instantly.",
                ],
            },
            {
                "id": "check-the-facts",
                "title": "Check the Facts",
                "when_to_use": "When you notice a strong emotional reaction and want to check whether it matches what's actually happening.",
                "duration_minutes": 5,
                "steps": [
                    "Identify the emotion and the story you're telling yourself about the situation.",
                    "Ask: what are the facts, separate from my interpretation? Would most people agree these are the facts?",
                    "Ask: what's the worst that could realistically happen — and could I cope with it if it did?",
                    "Ask: is the intensity of my emotion proportional to the actual facts, or to my interpretation of them?",
                    "If the emotion doesn't fit the facts, naming that mismatch often loosens its grip — pair with Opposite Action if it's still strong.",
                ],
            },
        ],
    },
    {
        "id": "interpersonal_effectiveness",
        "title": "Interpersonal Effectiveness",
        "description": "Asking for what you need and setting boundaries while keeping the relationship and your self-respect intact.",
        "skills": [
            {
                "id": "dear-man",
                "title": "DEAR MAN",
                "when_to_use": "When you need to ask for something or say no, and want to do it clearly without damaging the relationship.",
                "duration_minutes": 7,
                "steps": [
                    "Describe: state the facts of the situation, without judgment.",
                    "Express: share your feelings using 'I feel...' statements.",
                    "Assert: ask clearly for what you want, or say no clearly. Don't hint.",
                    "Reinforce: explain what's in it for the other person if they agree.",
                    "Mindful: stay focused on your goal — don't get pulled into unrelated arguments.",
                    "Appear confident: use a steady, confident tone and posture, even if you don't feel it yet.",
                    "Negotiate: be willing to give a little to get a little — offer alternatives if needed.",
                ],
            },
            {
                "id": "give",
                "title": "GIVE",
                "when_to_use": "When a conversation is getting tense and you want to stay in it without escalating.",
                "duration_minutes": 5,
                "steps": [
                    "Gentle: be respectful — no attacks, threats, or sarcasm, even if you're upset.",
                    "Interested: listen and show genuine interest in the other person's point of view; don't interrupt.",
                    "Validate: acknowledge the other person's feelings or perspective, even if you don't agree with it.",
                    "Easy manner: use a light touch — a bit of humor or warmth can go a long way in keeping the conversation collaborative.",
                ],
            },
        ],
    },
]
