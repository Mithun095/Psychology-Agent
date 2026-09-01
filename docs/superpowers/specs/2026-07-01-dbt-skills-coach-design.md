# DBT Skills Coach — Design Spec
Date: 2026-07-01
Feature: plan.md §2 / §12 #4 — "DBT Skills Coach"

---

## Goals

Deliver DBT's four modules as a structured, *interactive* library (distinct from the
existing passive RAG retrieval of `dbt_skill` entries in `mh_knowledge.jsonl`):

1. A browsable `/skills` page: modules → skills → step-by-step exercise → post-practice rating.
2. Practice tracking (`skill_practices` collection) so completions are visible to the user
   and (via existing consent/professional-access patterns) the clinician dashboard later.
3. A deterministic, zero-latency in-chat nudge: when a turn's signals match a skill, Aria's
   reply carries a `suggested_skill` in message metadata, rendered as a chip/deep-link in chat.

This is content + delivery + tracking. No new LLM calls, no changes to the LangGraph pipeline
or response latency.

---

## Content catalogue

Four modules, 11 skills total. Each skill: `id`, `module_id`, `title`, `when_to_use`,
`duration_minutes`, `steps: List[str]`. Content is standard DBT (Linehan skills-training
manual); 7 of 11 already have prose written for the RAG corpus (`data/processed/mh_knowledge.jsonl`,
ids `dbt_001`–`dbt_007`) — that prose is restructured into step arrays here, not rewritten.
4 are net new, authored the same way as the existing 7 (short, plain-language, source-cited).

| Module | Skill | Source |
|---|---|---|
| Mindfulness | Wise Mind | `dbt_007` (restructured) |
| Mindfulness | Observe · Describe · Participate ("What Skills") | new |
| Distress Tolerance | TIPP | `dbt_001` (restructured) |
| Distress Tolerance | ACCEPTS | `dbt_002` (restructured) |
| Distress Tolerance | IMPROVE the Moment | new |
| Distress Tolerance | Radical Acceptance | `dbt_003` (restructured) |
| Emotion Regulation | PLEASE | `dbt_004` (restructured) |
| Emotion Regulation | Opposite Action | `dbt_005` (restructured) |
| Emotion Regulation | Check the Facts | new |
| Interpersonal Effectiveness | DEAR MAN | `dbt_006` (restructured) |
| Interpersonal Effectiveness | GIVE | new |

This exact set covers every skill plan.md calls out by name (TIPP/ACCEPTS/IMPROVE,
check-the-facts/opposite-action, DEAR MAN/GIVE) plus one mindfulness skill each for balance.

Catalogue lives as one static Python module: `server/brain/prompts/dbt_skills.py`
(`DBT_MODULES: List[dict]`) — same pattern as the existing `GROUNDING_EXERCISES` dict in
`prompts/templates.py`. Both the brain's suggestion heuristic and the FastAPI service import
from this single source of truth.

---

## Architecture

```
FRONTEND                          BACKEND                           BRAIN
/skills page  ──GET /api/v1/skills/modules──►  skills.py router ──► prompts/dbt_skills.py
     │                                              │                (DBT_MODULES, static)
     │──POST /api/v1/skills/practice──────────────► skills.py router ──► skill_practices (Mongo)
     │──GET  /api/v1/skills/history───────────────► skills.py router ──► skill_practices (Mongo)

CHAT (existing pipeline, unchanged)
  WebSocket in → analyze → triage → respond → verify → WebSocket out
                                                   │
                              to_metadata() in app/services/brain.py
                                                   │
                              core.skills.suggest_skill(mood, crisis_level,
                                intent, clinical_categories)   ← pure function, no LLM call
                                                   │
                              metadata["suggested_skill"] = {id, module_id, title} | None
                                                   │
                     saved on Message.metadata, sent over WS, rendered as a chip in chat.tsx
```

No changes to `AgentState`, the LangGraph node graph, or `run_agent`. The suggestion is
computed by flattening fields the graph already produces — same integration point as the
existing `is_sarcastic` / `clinical_categories` metadata fields.

### Suggestion heuristic (`server/brain/core/skills.py`)

Pure function, evaluated in priority order, returns the first match or `None`:

```python
def suggest_skill(mood, crisis_level, intent, clinical_categories) -> Optional[dict]:
    if crisis_level in ("high", "critical"):
        return None  # crisis template + hotlines already own this turn
    if intent in ("smalltalk", "information", "checkin"):
        return None  # benign turns get no nudge
    categories = set(clinical_categories or [])

    if mood == "overwhelmed" or "anxiety" in categories:
        return TIPP if crisis_level in ("low", "medium") else ACCEPTS
    if "relationship" in categories:
        return DEAR_MAN
    if mood == "angry":
        return OPPOSITE_ACTION
    if mood == "anxious":
        return CHECK_THE_FACTS
    if mood == "lonely":
        return GIVE
    if mood == "confused":
        return WISE_MIND
    if mood == "sad" and "depression" in categories:
        return ACCEPTS
    return None
```

No session-level dedupe/cooldown: `process_message()` rebuilds `AgentState` fresh from
history every turn (confirmed in `app/services/brain.py`), so there is no persisted place to
track "already suggested this session" without new plumbing. If the same signal repeats next
turn, the same chip reappears — consistent with how the existing `crisis_level` chip already
behaves in chat.tsx. Explicitly a non-goal for this pass (see Non-Goals).

---

## Data model

```python
# server/app/models/skill_practice.py
class SkillPracticeModel(BaseModel):
    id: Optional[PyObjectId]
    user_id: str
    module_id: str
    skill_id: str
    rating: Optional[int]       # 1-5 "did this help?", set on completion, optional
    completed_at: datetime
```

Collection: `skill_practices`. Mirrors `ScreenerResult` / `MoodLog` in structure and intent.

---

## API (`server/app/api/v1/skills.py`, mirrors `safety_plan.py`)

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/skills/modules` | Full static catalogue (modules → skills → steps) |
| POST | `/api/v1/skills/practice` | Log a completed practice `{module_id, skill_id, rating?}` |
| GET | `/api/v1/skills/history` | User's practice log, newest first |

Registered in `main.py`: `app.include_router(skills.router, prefix="/api/v1/skills", tags=["Skills"])`.

---

## Frontend

- **New page `web/src/pages/skills.tsx`**: module list → skill list → step-through exercise
  view (numbered steps, one at a time, "Next"/"Done" — same interaction shape as the
  Safety Plan wizard) → on completion, an optional 1–5 "did this help?" rating → POST practice.
  Accepts `?skill=<id>` query param to deep-link directly into an exercise (used by the chat chip).
- **`chat.tsx`**: when a message's metadata includes `suggested_skill`, render a chip in the
  existing per-message insight strip (same place as the `mood`/`crisis_level` chips), e.g.
  `Chip("try: TIPP →")` linking to `/skills?skill=tipp`.
- **`Shell.tsx`**: add a "Skills" nav link.

---

## New Files

| File | Purpose |
|---|---|
| `server/brain/prompts/dbt_skills.py` | Static catalogue: `DBT_MODULES` |
| `server/brain/core/skills.py` | `suggest_skill()` deterministic heuristic |
| `server/app/models/skill_practice.py` | `SkillPracticeModel` |
| `server/app/services/skills.py` | catalogue passthrough + practice log CRUD |
| `server/app/api/v1/skills.py` | REST router |
| `web/src/pages/skills.tsx` | Skills library page + exercise wizard |

## Modified Files

| File | Change |
|---|---|
| `server/app/main.py` | register skills router |
| `server/app/services/brain.py` | `to_metadata()` calls `suggest_skill(...)`, adds `suggested_skill` key |
| `web/src/pages/chat.tsx` | render `suggested_skill` chip in insight strip |
| `web/src/components/Shell.tsx` | add Skills nav link |
| `HANDOFF.md` / `plan.md` | mark DBT Skills Coach done; also correct the already-stale CTRS/4-label/VERA-MH entries while touching these files |

---

## Error handling

- `suggest_skill()` wrapped in the same fail-open style as other metadata derivations — any
  exception yields `None` (no chip), never breaks the response path.
- Unknown `skill_id`/`module_id` in a practice POST → 404, validated against `DBT_MODULES`.
- Frontend skills page follows existing page error-banner conventions (see `screeners.tsx`).

## Testing

- Brain smoke test (existing convention): `venv/bin/python -c "from core.skills import suggest_skill; from prompts.dbt_skills import DBT_MODULES; print(len(DBT_MODULES))"`.
- Small table-driven check of `suggest_skill()` against representative signal combinations
  (overwhelmed/anxiety → tipp, relationship → dear_man, angry → opposite_action, etc.) — added
  as a `if __name__ == "__main__"` self-check in `core/skills.py`, consistent with this repo's
  lightweight-testing convention (no pytest suite currently exists for `brain/`).
- `tsc --noEmit` in `web/` before commit.
- Manual pass: complete one exercise end-to-end on `/skills`, confirm `skill_practices` write;
  send an overwhelmed-mood chat message, confirm the suggestion chip appears and deep-links correctly.

## Non-Goals

- No session-level suggestion dedupe/cooldown (see heuristic section).
- No clinician-dashboard UI for practice history in this pass (data is captured; a `/pro`
  view is a natural fast-follow, not required now).
- No LLM-authored or per-user-personalized exercise content — catalogue is static.
- No changes to the LangGraph graph, `AgentState`, or response latency.
