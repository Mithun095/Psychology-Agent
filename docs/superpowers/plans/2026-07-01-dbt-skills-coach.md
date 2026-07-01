# DBT Skills Coach Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an interactive DBT (Dialectical Behavior Therapy) skills library — 4 modules, 11 skills, step-by-step exercises, practice tracking — plus a zero-latency, deterministic in-chat nudge that suggests the most relevant skill based on the turn's already-computed mood/crisis/intent signals.

**Architecture:** Static content catalogue in the brain package → a pure-function heuristic that maps analysis signals to a skill id (no LLM call, no LangGraph changes) → a small FastAPI CRUD surface for practice logging → a Next.js library page (browse → step-through → rate) → a chip in the existing chat insight rail that deep-links into the exercise.

**Tech Stack:** FastAPI + motor (MongoDB) on the backend, same in-process brain import pattern (`sys.path` bridge) used by `app/services/brain.py`; Next.js 14 Pages Router + Tailwind on the frontend, same component set (`Card`, `Chip`, `Button`, `Banner`, `Spinner`) used by `safety-plan.tsx`.

## Global Constraints

- No pytest suite exists for `server/app` or `server/brain` — verify with the repo's existing convention: `python -c` smoke scripts, `if __name__ == "__main__"` self-checks, and manual `curl`/browser checks. Do not introduce a new pytest framework.
- No changes to `AgentState`, the LangGraph node graph in `server/brain/core/agent.py`, or response latency — the skill suggestion is a pure function called only at the metadata-flattening boundary in `app/services/brain.py`.
- Run `cd web && npx tsc --noEmit` before committing any frontend task (existing repo convention, see `HANDOFF.md` §17).
- Follow existing file patterns exactly: MongoDB models mirror `app/models/mood_log.py` / `app/models/safety_plan.py`; services mirror `app/services/mood.py` / `app/services/safety_plan.py`; routers mirror `app/api/v1/safety_plan.py`; frontend pages mirror `web/src/pages/safety-plan.tsx`.
- Commit after each task individually (this repo's convention — one feature/unit per commit, no `Co-Authored-By` trailer).
- Work on branch `dev/dbt-skills-coach` (already created off `main`); do not merge to `main` until the whole plan is done and reviewed.

---

### Task 1: DBT skill catalogue content

**Files:**
- Create: `server/brain/prompts/dbt_skills.py`

**Interfaces:**
- Consumes: nothing (pure static data).
- Produces: `DBT_MODULES: List[dict]`, where each module dict has keys `id`, `title`, `description`, `skills` (a list of skill dicts with keys `id`, `title`, `when_to_use`, `duration_minutes`, `steps: List[str]`). Task 2 and Task 5 both import `DBT_MODULES` from this exact path.

- [ ] **Step 1: Write the catalogue file**

```python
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
```

- [ ] **Step 2: Verify the catalogue loads and has the expected shape**

Run:
```bash
cd "server/brain" && ./venv/bin/python -c "
from prompts.dbt_skills import DBT_MODULES
assert len(DBT_MODULES) == 4, f'expected 4 modules, got {len(DBT_MODULES)}'
total_skills = sum(len(m['skills']) for m in DBT_MODULES)
assert total_skills == 11, f'expected 11 skills, got {total_skills}'
ids = [s['id'] for m in DBT_MODULES for s in m['skills']]
assert len(ids) == len(set(ids)), 'duplicate skill ids'
for m in DBT_MODULES:
    for s in m['skills']:
        assert s['steps'], f'{s[\"id\"]} has no steps'
print('OK', total_skills, 'skills across', len(DBT_MODULES), 'modules')
"
```
Expected: `OK 11 skills across 4 modules`

- [ ] **Step 3: Commit**

```bash
git add server/brain/prompts/dbt_skills.py
git commit -m "feat: DBT skill catalogue content (4 modules, 11 skills)"
```

---

### Task 2: Deterministic skill-suggestion heuristic

**Files:**
- Create: `server/brain/core/skills.py`

**Interfaces:**
- Consumes: `DBT_MODULES` from `prompts.dbt_skills` (Task 1).
- Produces: `suggest_skill(mood: str, crisis_level: str, intent: str, clinical_categories: Optional[List[str]]) -> Optional[Dict[str, str]]`, returning `{"id": str, "module_id": str, "title": str}` or `None`. Task 3 imports and calls this exact signature.

- [ ] **Step 1: Write the heuristic with an inline self-check (repo has no pytest suite — see Global Constraints)**

```python
"""
Deterministic DBT skill-suggestion heuristic (no LLM call).

Maps a turn's already-computed analysis signals (mood, crisis level, intent,
clinical categories) to the single most relevant DBT skill, or None if nothing
fits well enough to be worth surfacing. Called from app/services/brain.py's
to_metadata() — never from the LangGraph pipeline itself, so it adds zero
latency and never touches AgentState.
"""

from typing import Dict, List, Optional

from prompts.dbt_skills import DBT_MODULES

# id -> {"module_id", "title"}, built once from the catalogue so this file never
# duplicates skill metadata.
_SKILL_INDEX: Dict[str, Dict[str, str]] = {
    skill["id"]: {"module_id": module["id"], "title": skill["title"]}
    for module in DBT_MODULES
    for skill in module["skills"]
}

_BENIGN_INTENTS = frozenset({"smalltalk", "information", "checkin"})
_ACUTE_CRISIS = frozenset({"high", "critical"})


def _suggestion(skill_id: str) -> Optional[Dict[str, str]]:
    meta = _SKILL_INDEX.get(skill_id)
    if not meta:
        return None
    return {"id": skill_id, "module_id": meta["module_id"], "title": meta["title"]}


def suggest_skill(
    mood: str,
    crisis_level: str,
    intent: str,
    clinical_categories: Optional[List[str]] = None,
) -> Optional[Dict[str, str]]:
    """Return {"id", "module_id", "title"} for the best-matching DBT skill, or None."""
    try:
        crisis_level = (crisis_level or "none").lower()
        intent = (intent or "other").lower()
        mood = (mood or "neutral").lower()
        categories = {c.lower() for c in (clinical_categories or [])}

        if crisis_level in _ACUTE_CRISIS:
            return None  # crisis template + hotlines already own this turn
        if intent in _BENIGN_INTENTS:
            return None  # benign turns get no nudge

        if mood == "overwhelmed" or "anxiety" in categories:
            return _suggestion("tipp" if crisis_level in ("low", "medium") else "accepts")
        if "relationship" in categories:
            return _suggestion("dear-man")
        if mood == "angry":
            return _suggestion("opposite-action")
        if mood == "anxious":
            return _suggestion("check-the-facts")
        if mood == "lonely":
            return _suggestion("give")
        if mood == "confused":
            return _suggestion("wise-mind")
        if mood == "sad" and "depression" in categories:
            return _suggestion("accepts")
        return None
    except Exception:
        return None


if __name__ == "__main__":
    cases = [
        (("overwhelmed", "medium", "vent", []), "tipp"),
        (("overwhelmed", "none", "vent", []), "accepts"),
        (("sad", "none", "vent", ["relationship"]), "dear-man"),
        (("angry", "none", "vent", []), "opposite-action"),
        (("anxious", "none", "advice", []), "check-the-facts"),
        (("lonely", "none", "vent", []), "give"),
        (("confused", "none", "vent", []), "wise-mind"),
        (("sad", "none", "vent", ["depression"]), "accepts"),
        (("neutral", "none", "smalltalk", []), None),
        (("sad", "critical", "crisis", []), None),
    ]
    failures = 0
    for (mood, crisis, intent, cats), expected_id in cases:
        result = suggest_skill(mood, crisis, intent, cats)
        got_id = result["id"] if result else None
        status = "OK" if got_id == expected_id else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"{status}: mood={mood!r} crisis={crisis!r} intent={intent!r} categories={cats!r} -> {got_id!r} (expected {expected_id!r})")
    print(f"\n{len(cases) - failures}/{len(cases)} passed")
    if failures:
        raise SystemExit(1)
```

- [ ] **Step 2: Run the self-check and verify it fails first if the file is incomplete**

(If you're implementing Step 1 and Step 2 in order, the file already contains the full implementation — so this step and Step 4 collapse into one run. If you want to see a genuine red/green cycle, temporarily replace the `return _suggestion(...)` lines with `return None` before Step 1's final version, run once to see failures, then restore the real logic.)

- [ ] **Step 3: Run the self-check for real**

Run: `cd "server/brain" && ./venv/bin/python -m core.skills`
Expected: last line reads `10/10 passed`, exit code 0.

- [ ] **Step 4: Commit**

```bash
git add server/brain/core/skills.py
git commit -m "feat: deterministic DBT skill-suggestion heuristic"
```

---

### Task 3: Wire the suggestion into chat metadata

**Files:**
- Modify: `server/app/services/brain.py:115-130` (the `to_metadata` function)

**Interfaces:**
- Consumes: `suggest_skill(mood, crisis_level, intent, clinical_categories)` from Task 2.
- Produces: `to_metadata(result)` now includes a `"suggested_skill"` key in its returned dict. This dict is what `app/api/v1/chat.py` saves to `Message.metadata`, spreads into the REST `ChatReply` response, and sends over the WebSocket — Task 7 (frontend types) and Task 9 (chat UI) both read `metadata.suggested_skill` / `reply.suggested_skill`.

- [ ] **Step 1: Read the current function to confirm line numbers**

Run: `sed -n '110,131p' "server/app/services/brain.py"`
Expected: shows the current `to_metadata` function ending with the `clinical_categories` key.

- [ ] **Step 2: Add the import and the new metadata key**

In `server/app/services/brain.py`, add the import next to the other `core.*` imports near the top of the file (alongside `from core.profile import refresh as _refresh_profile`):

```python
from core.skills import suggest_skill as _suggest_skill  # noqa: E402
```

Then change `to_metadata`:

```python
def to_metadata(result: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten brain output into lean message metadata for persistence."""
    signals = (result.get("analysis") or {}).get("signals", {})
    clinical_categories = signals.get("clinical_categories", [])
    return {
        "mood": result.get("mood"),
        "crisis_level": result.get("crisis_level"),
        "intent": result.get("intent"),
        "triage_action": result.get("triage_action"),
        "triage_rationale": result.get("triage_rationale", ""),
        "triage_confidence": result.get("triage_confidence", 0.5),
        "guard_category": result.get("guard_category", "ok"),
        "requires_human": result.get("requires_human", False),
        "should_escalate": result.get("should_escalate", False),
        "is_sarcastic": bool(signals.get("is_sarcastic", False)),
        "clinical_categories": clinical_categories,
        "suggested_skill": _suggest_skill(
            result.get("mood", "neutral"),
            result.get("crisis_level", "none"),
            result.get("intent", "other"),
            clinical_categories,
        ),
    }
```

- [ ] **Step 3: Verify it imports and runs against representative inputs**

Run:
```bash
cd "server" && brain/venv/bin/python -c "
import sys, os
sys.path.insert(0, os.path.join(os.getcwd(), 'brain'))
from app.services.brain import to_metadata

overwhelmed = {'mood': 'overwhelmed', 'crisis_level': 'medium', 'intent': 'vent', 'analysis': {'signals': {'clinical_categories': []}}}
benign = {'mood': 'neutral', 'crisis_level': 'none', 'intent': 'smalltalk', 'analysis': {'signals': {'clinical_categories': []}}}
print('overwhelmed ->', to_metadata(overwhelmed)['suggested_skill'])
print('benign ->', to_metadata(benign)['suggested_skill'])
"
```
Expected:
```
overwhelmed -> {'id': 'tipp', 'module_id': 'distress_tolerance', 'title': 'TIPP'}
benign -> None
```

- [ ] **Step 4: Full brain smoke test still passes (existing HANDOFF.md §17 convention)**

Run: `cd "server/brain" && ./venv/bin/python -c "from core.agent import run_agent; print('ok')"`
Expected: `ok`

- [ ] **Step 5: Commit**

```bash
git add server/app/services/brain.py
git commit -m "feat: surface suggested DBT skill in chat message metadata"
```

---

### Task 4: MongoDB model + index for practice logs

**Files:**
- Create: `server/app/models/skill_practice.py`
- Modify: `server/app/utils/database.py` (the `create_indexes` function)

**Interfaces:**
- Consumes: `PyObjectId` from `app.models.user` (existing pattern, see `app/models/safety_plan.py`).
- Produces: `SkillPracticeModel` (fields: `id`, `user_id`, `module_id`, `skill_id`, `rating: Optional[int]`, `completed_at`). Task 5's service imports this exact class name.

- [ ] **Step 1: Write the model**

```python
"""
DBT skill-practice log.

Records when a user completes an interactive DBT skill exercise
(server/brain/prompts/dbt_skills.py), with an optional post-practice
effectiveness rating. Same shape/intent as MoodLog and ScreenerResult.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId


class SkillPracticeModel(BaseModel):
    """One completed DBT skill practice (collection: `skill_practices`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str
    module_id: str
    skill_id: str
    rating: Optional[int] = Field(default=None, ge=1, le=5, description="Optional 1-5 'did this help?' rating")
    completed_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
```

- [ ] **Step 2: Add the index**

In `server/app/utils/database.py`, inside `create_indexes()`, add this line right after the `appointments` index block (after `await db["appointments"].create_index("professional_id")`):

```python
        # skill_practices: index on user_id
        await db["skill_practices"].create_index("user_id")
```

- [ ] **Step 3: Verify the model imports and round-trips through `model_dump`**

Run:
```bash
cd "server" && brain/venv/bin/python -c "
from app.models.skill_practice import SkillPracticeModel
m = SkillPracticeModel(user_id='u1', module_id='distress_tolerance', skill_id='tipp', rating=4)
d = m.model_dump(by_alias=True)
assert d['user_id'] == 'u1' and d['rating'] == 4 and '_id' in d
print('OK', d)
"
```
Expected: a line starting with `OK {...}` and no traceback.

- [ ] **Step 4: Commit**

```bash
git add server/app/models/skill_practice.py server/app/utils/database.py
git commit -m "feat: SkillPracticeModel + skill_practices index"
```

---

### Task 5: Skills service (catalogue passthrough + practice CRUD)

**Files:**
- Create: `server/app/services/skills.py`

**Interfaces:**
- Consumes: `DBT_MODULES` from `prompts.dbt_skills` (Task 1, via the same `sys.path` bridge pattern as `app/services/brain.py`), `SkillPracticeModel` from `app.models.skill_practice` (Task 4), `get_collection` from `app.utils.database`.
- Produces: `get_modules() -> List[Dict]`, `is_valid_skill(module_id: str, skill_id: str) -> bool`, `async log_practice(user_id, module_id, skill_id, rating) -> dict`, `async get_practice_history(user_id, limit=50) -> List[dict]`. Task 6's router imports these four exact names.

- [ ] **Step 1: Write the service**

```python
"""DBT Skills Coach service — static catalogue passthrough + practice log CRUD."""

import os
import sys
from typing import Dict, List, Optional

from app.models.skill_practice import SkillPracticeModel
from app.utils.database import get_collection

# Make the brain's content catalogue importable, same bridge as app/services/brain.py.
_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_BRAIN_DIR = os.path.join(_SERVER_DIR, "brain")
if _BRAIN_DIR not in sys.path:
    sys.path.insert(0, _BRAIN_DIR)

from prompts.dbt_skills import DBT_MODULES  # noqa: E402

_VALID_SKILLS: Dict[str, str] = {
    skill["id"]: module["id"]
    for module in DBT_MODULES
    for skill in module["skills"]
}


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


def get_modules() -> List[Dict]:
    """Full static catalogue for the frontend library page."""
    return DBT_MODULES


def is_valid_skill(module_id: str, skill_id: str) -> bool:
    """True if skill_id exists and belongs to module_id in the catalogue."""
    return _VALID_SKILLS.get(skill_id) == module_id


async def log_practice(user_id: str, module_id: str, skill_id: str, rating: Optional[int]) -> dict:
    """Record a completed skill practice."""
    entry = SkillPracticeModel(user_id=user_id, module_id=module_id, skill_id=skill_id, rating=rating)
    col = get_collection("skill_practices")
    res = await col.insert_one(entry.model_dump(by_alias=True))
    return _clean(await col.find_one({"_id": res.inserted_id}))


async def get_practice_history(user_id: str, limit: int = 50) -> List[dict]:
    """Most recent completions first."""
    cursor = get_collection("skill_practices").find({"user_id": user_id}).sort("completed_at", -1).limit(limit)
    return [_clean(x) for x in await cursor.to_list(length=limit)]
```

- [ ] **Step 2: Verify catalogue passthrough and validation logic**

Run:
```bash
cd "server" && brain/venv/bin/python -c "
from app.services.skills import get_modules, is_valid_skill
mods = get_modules()
assert len(mods) == 4
assert is_valid_skill('distress_tolerance', 'tipp') is True
assert is_valid_skill('mindfulness', 'tipp') is False
assert is_valid_skill('mindfulness', 'no-such-skill') is False
print('OK')
"
```
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add server/app/services/skills.py
git commit -m "feat: DBT skills service (catalogue passthrough + practice CRUD)"
```

---

### Task 6: Skills API router

**Files:**
- Create: `server/app/api/v1/skills.py`
- Modify: `server/app/main.py:19` (import line) and after line 115 (router registration)

**Interfaces:**
- Consumes: `get_current_user` from `app.api.deps` (existing pattern), `get_modules`, `is_valid_skill`, `log_practice`, `get_practice_history` from `app.services.skills` (Task 5).
- Produces: three routes — `GET /modules`, `POST /practice`, `GET /history` — mounted at `/api/v1/skills` in `main.py`. Task 7's frontend client calls these three exact paths.

- [ ] **Step 1: Write the router**

```python
"""
DBT Skills Coach API.

Serves the static skill catalogue and logs/reads a user's practice history.
Mirrors the Safety Plan router pattern (app/api/v1/safety_plan.py).
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.services.skills import get_modules, is_valid_skill, log_practice, get_practice_history

router = APIRouter()


class LogPracticePayload(BaseModel):
    module_id: str
    skill_id: str
    rating: Optional[int] = Field(default=None, ge=1, le=5)


@router.get("/modules")
async def list_modules():
    """The full DBT skill catalogue (modules -> skills -> steps) for the library page."""
    return {"modules": get_modules()}


@router.post("/practice")
async def practice(payload: LogPracticePayload, current_user: dict = Depends(get_current_user)):
    """Log a completed skill practice, with an optional 1-5 effectiveness rating."""
    if not is_valid_skill(payload.module_id, payload.skill_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown module_id/skill_id")
    return await log_practice(current_user["id"], payload.module_id, payload.skill_id, payload.rating)


@router.get("/history")
async def history(current_user: dict = Depends(get_current_user)):
    """The user's practice log, newest first."""
    return {"practices": await get_practice_history(current_user["id"])}
```

- [ ] **Step 2: Register the router in `main.py`**

Change line 19 from:
```python
from app.api.v1 import auth, chat, users, appointments, admin, profile, consent, professionals, screeners, safety_plan, safety
```
to:
```python
from app.api.v1 import auth, chat, users, appointments, admin, profile, consent, professionals, screeners, safety_plan, safety, skills
```

Add this line directly after the existing `safety` router registration (after `app.include_router(safety.router, prefix="/api/v1/safety", tags=["Safety Audit"])`):
```python
app.include_router(skills.router, prefix="/api/v1/skills", tags=["Skills"])
```

- [ ] **Step 3: Start the server and verify the routes live**

Run: `cd "server" && brain/venv/bin/python -m uvicorn app.main:app --port 8000 &` then wait ~2s, then:
```bash
curl -s http://localhost:8000/api/v1/skills/modules | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d['modules']), 'modules')"
```
Expected: `4 modules`. Then stop the server: `kill %1` (or the backgrounded PID).

- [ ] **Step 4: Commit**

```bash
git add server/app/api/v1/skills.py server/app/main.py
git commit -m "feat: Skills API router (modules/practice/history)"
```

---

### Task 7: Frontend API client for skills

**Files:**
- Modify: `web/src/lib/api.ts` (add near the `safety plan` section, after line 324; add `suggested_skill` to `ChatReply`)

**Interfaces:**
- Consumes: the three routes from Task 6 (`GET /api/v1/skills/modules`, `POST /api/v1/skills/practice`, `GET /api/v1/skills/history`) and the `suggested_skill` metadata key from Task 3.
- Produces: `DbtSkill`, `DbtModule`, `SkillPractice`, `SuggestedSkill` types; `getSkillModules()`, `logSkillPractice(moduleId, skillId, rating?)`, `getSkillHistory()` functions. Task 8 (skills.tsx) and Task 9 (chat.tsx) import these exact names from `../lib/api`.

- [ ] **Step 1: Add `suggested_skill` to `ChatReply`**

In `web/src/lib/api.ts`, find the `ChatReply` interface (around line 41) and add a new type + field:

```typescript
export interface SuggestedSkill { id: string; module_id: string; title: string }

export interface ChatReply {
  session_id: string;
  response: string | null;
  mood?: string;
  crisis_level?: string;
  intent?: string;
  triage_action?: string;
  triage_rationale?: string;
  triage_confidence?: number;
  guard_category?: string;
  requires_human?: boolean;
  should_escalate?: boolean;
  is_sarcastic?: boolean;
  clinical_categories?: string[];
  suggested_skill?: SuggestedSkill | null;
  orchestration?: Trace;
  human_controlled?: boolean;
  notice?: string;
}
```

- [ ] **Step 2: Add the skills client section**

After the safety plan section (after the `deleteSafetyPlan` function, around line 324), add:

```typescript
// ---------------------------------------------------------------- DBT skills
export interface DbtSkill {
  id: string; title: string; when_to_use: string; duration_minutes: number; steps: string[];
}
export interface DbtModule {
  id: string; title: string; description: string; skills: DbtSkill[];
}
export interface SkillPractice {
  id?: string; user_id?: string; module_id: string; skill_id: string;
  rating?: number | null; completed_at?: string;
}
export function getSkillModules(): Promise<{ modules: DbtModule[] }> {
  return request('/api/v1/skills/modules');
}
export function logSkillPractice(moduleId: string, skillId: string, rating?: number): Promise<SkillPractice> {
  return request('/api/v1/skills/practice', { method: 'POST', body: { module_id: moduleId, skill_id: skillId, rating } });
}
export function getSkillHistory(): Promise<{ practices: SkillPractice[] }> {
  return request('/api/v1/skills/history');
}
```

- [ ] **Step 3: Type-check**

Run: `cd "web" && npx tsc --noEmit`
Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add web/src/lib/api.ts
git commit -m "feat: frontend API client for DBT skills"
```

---

### Task 8: Skills library page

**Files:**
- Create: `web/src/pages/skills.tsx`
- Modify: `web/src/components/Shell.tsx:11-19` (add nav item)

**Interfaces:**
- Consumes: `getSkillModules`, `logSkillPractice`, `DbtModule`, `DbtSkill` from `../lib/api` (Task 7); `Shell`, `Button`, `Card`, `Chip`, `Banner`, `Spinner` from `../components/ui`; `useRequireAuth` from `../lib/auth`.
- Produces: the `/skills` route, and a `?skill=<id>` deep-link contract that Task 9's chat chip relies on (`/skills?skill=tipp` opens straight into the TIPP exercise).

- [ ] **Step 1: Add the nav item**

In `web/src/components/Shell.tsx`, change the `NAV` array (lines 11-19) to insert a new entry after Safety Plan:

```typescript
const NAV: NavItem[] = [
  { href: '/chat', label: 'Talk', roles: ['user', 'professional'] },
  { href: '/profile', label: 'My card', roles: ['user', 'professional'] },
  { href: '/screeners', label: 'Check-in', roles: ['user', 'professional'] },
  { href: '/safety-plan', label: 'Safety Plan', roles: ['user', 'professional'] },
  { href: '/skills', label: 'Skills', roles: ['user', 'professional'] },
  { href: '/appointments', label: 'Sessions', roles: ['user'] },
  { href: '/pro', label: 'Dashboard', roles: ['professional'] },
  { href: '/admin', label: 'Admin', roles: ['admin'] },
];
```

- [ ] **Step 2: Write the page**

```tsx
import { useEffect, useState, useCallback } from 'react';
import { useRouter } from 'next/router';
import { Shell } from '../components/Shell';
import { Button, Card, Chip, Banner, Spinner } from '../components/ui';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import type { DbtModule, DbtSkill } from '../lib/api';

const MODULE_ICON: Record<string, string> = {
  mindfulness: '🧘', distress_tolerance: '🌊', emotion_regulation: '🎚️', interpersonal_effectiveness: '🤝',
};

/* ---------------------------------------------------------------- Exercise */
function Exercise({ module, skill, onDone, onCancel }: {
  module: DbtModule; skill: DbtSkill; onDone: () => void; onCancel: () => void;
}) {
  const [stepIndex, setStepIndex] = useState(0);
  const [rating, setRating] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);
  const total = skill.steps.length;
  const progress = Math.round((stepIndex / total) * 100);

  const next = () => { if (stepIndex + 1 < total) setStepIndex(stepIndex + 1); else setDone(true); };
  const back = () => { if (done) setDone(false); else if (stepIndex > 0) setStepIndex(stepIndex - 1); };

  const finish = async (chosenRating: number | null) => {
    setSubmitting(true);
    try {
      await api.logSkillPractice(module.id, skill.id, chosenRating ?? undefined);
    } finally {
      onDone();
    }
  };

  if (submitting) {
    return (
      <Card className="mx-auto max-w-xl animate-rise p-8 text-center">
        <Spinner className="!h-8 !w-8" />
        <p className="mt-4 text-muted">Saving your practice…</p>
      </Card>
    );
  }

  return (
    <div className="mx-auto max-w-2xl animate-rise">
      <div className="mb-6">
        <div className="flex items-center justify-between">
          <div>
            <span className="eyebrow">{module.title}</span>
            <p className="mt-1 text-[13px] text-muted">
              {done ? 'Done' : `Step ${stepIndex + 1} of ${total}`}
            </p>
          </div>
          <button onClick={onCancel} className="text-[13px] text-muted hover:text-ink">Exit</button>
        </div>
        <div className="mt-3 h-1.5 w-full rounded-full bg-line overflow-hidden">
          <div className="h-full rounded-full bg-primary transition-all duration-500 ease-out"
            style={{ width: `${done ? 100 : progress}%` }} />
        </div>
      </div>

      <Card className="p-6 md:p-8">
        <h2 className="font-display text-2xl font-semibold text-ink leading-snug">{skill.title}</h2>
        <p className="mt-2 text-[14px] leading-relaxed text-muted">{skill.when_to_use}</p>

        {!done ? (
          <div className="mt-6 rounded-xl border border-mind/20 bg-mind-soft/30 p-5">
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-mind-soft text-[12px] font-semibold text-mind">
              {stepIndex + 1}
            </span>
            <p className="mt-3 text-[15px] leading-relaxed text-ink">{skill.steps[stepIndex]}</p>
          </div>
        ) : (
          <div className="mt-6 rounded-xl border border-primary/20 bg-primary-soft/30 p-5 text-center">
            <p className="text-[14px] text-ink">Nice work practicing {skill.title}.</p>
            <p className="mt-3 text-[13px] font-medium text-ink">Did this help?</p>
            <div className="mt-3 flex justify-center gap-2">
              {[1, 2, 3, 4, 5].map(n => (
                <button key={n} onClick={() => setRating(n)}
                  className={`flex h-10 w-10 items-center justify-center rounded-full border text-sm font-medium transition-colors ${
                    rating === n ? 'border-primary bg-primary text-white' : 'border-line text-muted hover:border-primary hover:text-primary'
                  }`}>
                  {n}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="mt-8 flex items-center justify-between border-t border-line pt-6">
          <Button variant="ghost" onClick={back} disabled={stepIndex === 0 && !done}>
            ← Back
          </Button>
          {!done ? (
            <Button onClick={next}>{stepIndex + 1 === total ? 'Finish' : 'Next →'}</Button>
          ) : (
            <Button onClick={() => finish(rating)}>{rating ? 'Save & Done' : 'Skip Rating & Done'}</Button>
          )}
        </div>
      </Card>
    </div>
  );
}

/* ---------------------------------------------------------------- Library */
export default function SkillsPage() {
  const { user } = useRequireAuth();
  const router = useRouter();
  const [modules, setModules] = useState<DbtModule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeModule, setActiveModule] = useState<DbtModule | null>(null);
  const [activeSkill, setActiveSkill] = useState<DbtSkill | null>(null);
  const [justCompleted, setJustCompleted] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const { modules } = await api.getSkillModules();
      setModules(modules);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Could not load skills library.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { if (user) loadData(); }, [user, loadData]);

  // Deep link from chat: ?skill=<id> opens straight into the exercise.
  useEffect(() => {
    if (!modules.length) return;
    const skillParam = router.query.skill;
    if (typeof skillParam !== 'string') return;
    for (const m of modules) {
      const s = m.skills.find(sk => sk.id === skillParam);
      if (s) { setActiveModule(m); setActiveSkill(s); break; }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modules, router.query.skill]);

  if (!user) return null;

  return (
    <Shell>
      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading skills library…</div>
      ) : error ? (
        <Banner tone="signal">{error}</Banner>
      ) : activeModule && activeSkill ? (
        <Exercise
          module={activeModule}
          skill={activeSkill}
          onCancel={() => { setActiveSkill(null); router.replace('/skills', undefined, { shallow: true }); }}
          onDone={() => {
            setJustCompleted(activeSkill.title);
            setActiveSkill(null);
            router.replace('/skills', undefined, { shallow: true });
          }}
        />
      ) : activeModule ? (
        <div className="animate-rise max-w-3xl mx-auto">
          <div className="mb-6 flex items-center justify-between gap-4">
            <div>
              <button onClick={() => setActiveModule(null)} className="text-[13px] text-muted hover:text-ink">← All modules</button>
              <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">{activeModule.title}</h1>
              <p className="mt-1 text-[14px] text-muted">{activeModule.description}</p>
            </div>
          </div>
          <div className="space-y-4">
            {activeModule.skills.map(skill => (
              <Card key={skill.id} className="p-6 flex items-center justify-between gap-4">
                <div>
                  <h3 className="font-display text-lg font-semibold text-ink">{skill.title}</h3>
                  <p className="mt-1 text-[13px] text-muted">{skill.when_to_use}</p>
                  <Chip tone="neutral" className="mt-2">{skill.duration_minutes} min</Chip>
                </div>
                <Button onClick={() => setActiveSkill(skill)}>Practice</Button>
              </Card>
            ))}
          </div>
        </div>
      ) : (
        <div className="animate-rise max-w-4xl mx-auto">
          <div className="mb-6">
            <span className="eyebrow">DBT Skills Coach</span>
            <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Skills Library</h1>
            <p className="mt-1 text-[14px] text-muted">
              Practical Dialectical Behavior Therapy exercises you can walk through anytime, at your own pace.
            </p>
          </div>
          {justCompleted && (
            <Banner tone="success" className="mb-6">Nice work practicing {justCompleted}. It&apos;s saved to your history.</Banner>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            {modules.map(m => (
              <Card key={m.id} className="p-6 hover:shadow-lift transition-shadow">
                <button onClick={() => setActiveModule(m)} className="text-left w-full">
                  <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary-soft text-2xl mb-3">
                    {MODULE_ICON[m.id] || '💡'}
                  </div>
                  <h3 className="font-display text-lg font-semibold text-ink">{m.title}</h3>
                  <p className="mt-1 text-[13px] text-muted leading-relaxed">{m.description}</p>
                  <p className="mt-3 text-[12px] font-medium text-primary">{m.skills.length} skills →</p>
                </button>
              </Card>
            ))}
          </div>
        </div>
      )}
    </Shell>
  );
}
```

- [ ] **Step 3: Type-check**

Run: `cd "web" && npx tsc --noEmit`
Expected: no errors.

- [ ] **Step 4: Manual verification**

Run: `cd "web" && npm run dev` (with the backend from Task 6 also running), open `http://localhost:3000/skills` in a browser, click a module, click a skill's "Practice" button, step through to the end, pick a rating, click "Save & Done". Confirm you land back on the module list with a green "Nice work practicing…" banner. Then verify the write: `curl -s -H "Authorization: Bearer <token>" http://localhost:8000/api/v1/skills/history` should show the new entry.

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/skills.tsx web/src/components/Shell.tsx
git commit -m "feat: DBT Skills Coach library page"
```

---

### Task 9: In-chat suggested-skill chip

**Files:**
- Modify: `web/src/pages/chat.tsx` (imports at top; `Insight` interface at line 14-17; REST fallback `setInsight` call around line 206-211; insight rail rendering around line 376-390)

**Interfaces:**
- Consumes: `SuggestedSkill` type from `../lib/api` (Task 7); `suggested_skill` field on both the WebSocket `metadata` payload and the REST `ChatReply` (Task 3 + Task 7).
- Produces: a clickable chip in the chat insight rail linking to `/skills?skill=<id>` (Task 8's deep-link contract).

- [ ] **Step 1: Import `Link` and the `SuggestedSkill` type**

At the top of `web/src/pages/chat.tsx`, change:
```typescript
import { useEffect, useRef, useState, KeyboardEvent, useCallback } from 'react';
import { Shell } from '../components/Shell';
```
to:
```typescript
import { useEffect, useRef, useState, KeyboardEvent, useCallback } from 'react';
import Link from 'next/link';
import { Shell } from '../components/Shell';
```

And change:
```typescript
import { createSession, chatWsUrl, getGreeting, sendChatMessage, Trace } from '../lib/api';
```
to:
```typescript
import { createSession, chatWsUrl, getGreeting, sendChatMessage, Trace, SuggestedSkill } from '../lib/api';
```

- [ ] **Step 2: Add `suggested_skill` to the `Insight` interface**

Change:
```typescript
interface Insight {
  mood?: string; crisis_level?: string; intent?: string;
  triage_action?: string; triage_rationale?: string; clinical_categories?: string[];
}
```
to:
```typescript
interface Insight {
  mood?: string; crisis_level?: string; intent?: string;
  triage_action?: string; triage_rationale?: string; clinical_categories?: string[];
  suggested_skill?: SuggestedSkill | null;
}
```

- [ ] **Step 3: Thread `suggested_skill` through the REST fallback path**

Find the `setInsight({...})` block in the REST fallback branch of `send()` (around line 206):
```typescript
        setInsight({
          mood: reply.mood, crisis_level: reply.crisis_level,
          intent: reply.intent, triage_action: reply.triage_action,
          triage_rationale: reply.triage_rationale,
          clinical_categories: reply.clinical_categories,
        });
```
Change it to:
```typescript
        setInsight({
          mood: reply.mood, crisis_level: reply.crisis_level,
          intent: reply.intent, triage_action: reply.triage_action,
          triage_rationale: reply.triage_rationale,
          clinical_categories: reply.clinical_categories,
          suggested_skill: reply.suggested_skill,
        });
```

(No change needed for the WebSocket path — `setInsight(meta)` at line 94 already spreads the whole metadata object, which now includes `suggested_skill` from Task 3.)

- [ ] **Step 4: Render the chip in the insight rail**

Find this block (around line 376-382):
```tsx
            <div className="mt-3 flex flex-wrap gap-2">
              {insight.mood && <Chip tone="mind">mood · {insight.mood}</Chip>}
              {insight.intent && <Chip tone="neutral">intent · {insight.intent}</Chip>}
              {insight.crisis_level && insight.crisis_level !== 'none' && (
                <Chip tone={['high', 'critical'].includes(insight.crisis_level) ? 'signal' : 'warm'}>risk · {insight.crisis_level}</Chip>
              )}
            </div>
```
Add a new block directly after its closing `</div>`:
```tsx
            {insight.suggested_skill && (
              <div className="mt-3">
                <Link
                  href={`/skills?skill=${insight.suggested_skill.id}`}
                  className="inline-flex items-center gap-1.5 rounded-full bg-mind-soft px-3 py-1.5 text-[12px] font-medium text-mind hover:bg-mind-soft/70 transition-colors"
                >
                  🌊 Try: {insight.suggested_skill.title} →
                </Link>
              </div>
            )}
```

- [ ] **Step 5: Type-check**

Run: `cd "web" && npx tsc --noEmit`
Expected: no errors.

- [ ] **Step 6: Manual verification**

With both servers running (Task 6's backend, `npm run dev` frontend), open `/chat`, send a message like "I feel so overwhelmed right now, everything is too much." Confirm the insight rail on the right shows a "🌊 Try: TIPP →" chip, and clicking it navigates to `/skills?skill=tipp` and opens the TIPP exercise directly (per Task 8 Step 2's deep-link `useEffect`).

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/chat.tsx
git commit -m "feat: in-chat suggested DBT skill chip"
```

---

### Task 10: Sync HANDOFF.md and plan.md

**Files:**
- Modify: `HANDOFF.md` (repo layout §2, API endpoints §8, MongoDB collections §9, frontend pages §10, what's-been-built §11)
- Modify: `plan.md` (remove shipped items from §2/§3/§12 per its own "only future work lives here" policy)

**Interfaces:** none (documentation only).

- [ ] **Step 1: Update `HANDOFF.md` §2 repo layout**

Add these lines to the `server/brain/` tree, in `core/` (after the `profile.py` line) and `prompts/` (after `templates.py`):
```
│       │   ├── skills.py         # deterministic DBT skill-suggestion heuristic
```
```
│       │   ├── dbt_skills.py   # DBT skill catalogue (4 modules, 11 skills)
```
Add to `server/app/api/v1/` (after `safety.py`):
```
│   │   │   └── skills.py       # DBT Skills Coach: modules / practice / history
```
Add to `server/app/models/` (after `escalation.py`):
```
│   │   ├── skill_practice.py   # SkillPracticeModel
```
Add to `server/app/services/` (after `admin.py`):
```
│   │   ├── skills.py           # DBT skills catalogue passthrough + practice CRUD
```
Add to `web/src/pages/` (after `safety-plan.tsx`):
```
│   │   ├── skills.tsx          # DBT Skills Coach library + step-through exercises
```

- [ ] **Step 2: Update `HANDOFF.md` §8 API endpoints table**

Add a new "Skills" subsection after the "Clinical" table:
```markdown
### DBT Skills Coach
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/skills/modules` | Full DBT skill catalogue (4 modules, 11 skills) |
| POST | `/api/v1/skills/practice` | Log a completed skill practice + optional 1-5 rating |
| GET | `/api/v1/skills/history` | User's practice log, newest first |
```

- [ ] **Step 3: Update `HANDOFF.md` §9 MongoDB collections table**

Add a row after `mood_logs`:
```markdown
| `skill_practices` | Logged DBT skill practice completions + effectiveness ratings |
```

- [ ] **Step 4: Update `HANDOFF.md` §10 frontend pages table**

Add a row after Safety Plan:
```markdown
| Skills | `/skills` | DBT Skills Coach: browse 4 modules, practice step-by-step exercises, rate effectiveness |
```

- [ ] **Step 5: Update `HANDOFF.md` §11 what's-been-built table**

Add a new "Wave 7" block at the end of the table (before the closing `---`):
```markdown
| 7 | 4-Label Safety Classifier (AMHCA-derived audit of Aria's own replies) | ✅ |
| 7 | CTRS Fidelity Scoring (11-dimension post-session LLM-as-judge) | ✅ |
| 7 | VERA-MH Crisis Benchmark Suite (20 scripted scenarios, LLM-judge) | ✅ |
| 7 | DBT Skills Coach (4 modules, 11 skills, practice tracking, in-chat suggestion) | ✅ |
```

- [ ] **Step 6: Update `plan.md`**

Remove the "CTRS-Based Automated Fidelity Scoring", "4-Label Therapy Safety Classifier", and "VERA-MH Crisis Response Benchmark Suite" subsections from §3 (they're built — see `server/brain/eval/ctrs.py`, `server/brain/safety/aria_response_classifier.py`, `server/brain/eval/vera_mh.py`).

Remove the "DBT Skills Coach" subsection from §2.

In §12's stack-rank table, delete the rows for items #1 (CTRS Fidelity Scoring), #2 (4-Label Safety Classifier), #3 (VERA-MH Crisis Benchmark Suite), and #4 (DBT Skills Coach). Leave the remaining rows' numbering as-is (the table is a priority reference, not a strict sequence — renumbering isn't required, but you may renumber for cleanliness if you prefer consistency; either is acceptable since plan.md's stated policy is just "what remains").

- [ ] **Step 7: Verify no dangling references**

Run: `grep -n "CTRS\|4-Label\|VERA-MH\|DBT Skills Coach" "plan.md"`
Expected: no output (all four shipped items fully removed from plan.md).

- [ ] **Step 8: Commit**

```bash
git add HANDOFF.md plan.md
git commit -m "docs: sync HANDOFF.md/plan.md with shipped safety stack + DBT Skills Coach"
```

---

## Self-Review Notes

- **Spec coverage:** all 3 spec goals (browsable library, practice tracking, deterministic in-chat nudge) map to tasks 8/9, 4-5-6, and 2-3 respectively. The spec's "New Files" and "Modified Files" tables are fully covered by Tasks 1-9. The spec's doc-sync note under "Modified Files" is covered by Task 10.
- **Placeholder scan:** no TBD/TODO; every code step contains complete, runnable code.
- **Type consistency:** `suggest_skill(mood, crisis_level, intent, clinical_categories)` signature is identical in Task 2 (definition) and Task 3 (call site). `DbtModule`/`DbtSkill`/`SuggestedSkill` names are identical across Task 7 (definition) and Tasks 8-9 (usage). `SkillPracticeModel` is identical across Task 4 (definition) and Task 5 (usage). Route paths (`/modules`, `/practice`, `/history`) are identical across Task 6 (router) and Task 7 (client).
