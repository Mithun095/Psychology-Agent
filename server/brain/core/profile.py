"""
Profile Updater agent.

Maintains a user's rolling **Profile Card** across turns: it folds the latest
exchange into a concise rolling summary and a short list of durable key facts.
Deterministic signals (mood trend, issue categories, risk) are merged by the
backend; this agent owns the *narrative* fields that need an LLM.

Kept in the agent package so it uses the same Groq router + key pool as the brain.
"""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator
from langchain_core.messages import SystemMessage, HumanMessage

from core.config import settings
from core.llm import get_llm
from core import trace


class FactTriple(BaseModel):
    """One typed fact the user stated or confirmed this turn."""
    model_config = ConfigDict(extra="ignore")

    subject: str
    relation: str
    object: str


class ProfileDelta(BaseModel):
    """The narrative fields the Profile Updater rewrites each turn."""
    model_config = ConfigDict(extra="ignore")

    rolling_summary: str = Field(default="", description="2-4 sentence summary of what the user is going through")
    key_facts: List[str] = Field(default_factory=list, description="Durable facts worth remembering across sessions")
    facts: List[FactTriple] = Field(default_factory=list, description="Typed facts stated or confirmed in the latest exchange")

    @field_validator("facts", mode="before")
    @classmethod
    def _drop_malformed(cls, v):
        # A bad triple must not fail the whole delta and freeze the summary.
        if not isinstance(v, list):
            return []
        return [
            f for f in v
            if isinstance(f, dict) and all(isinstance(f.get(k), str) for k in ("subject", "relation", "object"))
        ]


_SYS = """You maintain a private clinical-style Profile Card for one user in a mental-health
support chat. You are given the existing rolling summary, the existing key facts, and the
latest exchange. Update them.

- rolling_summary: a warm, factual 2-4 sentence summary of what this person is going through
  over time (their situation, struggles, what helps). Evolve it — don't just restate the last
  message. Never diagnose; describe.
- key_facts: a SHORT deduplicated list of durable, specific facts worth remembering across
  sessions (e.g. "Final-year student", "Conflict with father", "Trouble sleeping for weeks").
  Keep at most ~12, drop stale/trivial ones. Omit anything sensitive that wasn't actually said.
- facts: typed facts the user stated or re-confirmed in the LATEST exchange only, as
  {"subject", "relation", "object"} triples. Use "user" as the subject for the person
  themselves. Short snake_case relations (e.g. "attends", "works_at", "lives_with",
  "conflict_with", "sleeps"). Reuse the exact subject+relation of an existing current
  fact when the user updates it (e.g. user/attends/weekly therapy -> user/attends/no therapy)
  so the old one can be retired. Return [] if nothing factual was said.

Return a JSON object with these fields:
- "rolling_summary": string
- "key_facts": array of strings
- "facts": array of {"subject": string, "relation": string, "object": string}"""


_FACT_CAP = 40


# Relations that hold ONE current value: a new object supersedes the old one. Every
# other relation is multi-valued (user/conflict_with/father AND .../boss are both true).
_SINGLE_VALUED = frozenset({
    "attends", "works_at", "lives_in", "studies_at", "relationship_status", "job",
    "occupation", "sleeps", "age",
})


def _key(subject: str, relation: str) -> tuple:
    return (subject.strip().lower(), relation.strip().lower())


def active_facts(facts: List[Dict]) -> List[Dict]:
    """Facts not yet superseded by a newer statement."""
    return [f for f in facts if not f.get("superseded_by")]


def merge_facts(existing: List[Dict], new: List[FactTriple], now: Optional[datetime] = None) -> List[Dict]:
    """Fold this turn's triples into the stored fact list, deterministically.

    Same subject+relation+object as an active fact -> bump last_confirmed.
    Same subject+relation, different object -> for a single-valued relation
    (_SINGLE_VALUED) the old fact is superseded (bi-temporal: it stays on record,
    marked with what replaced it); otherwise both are kept. A fact added earlier in
    this same call is never superseded by its sibling.
    """
    now = now or datetime.utcnow()
    out = [dict(f) for f in existing]
    added = []  # ids of facts appended in this call
    for t in new:
        s, r, o = t.subject.strip(), t.relation.strip(), t.object.strip()
        if not (s and r and o):
            continue
        same = [f for f in active_facts(out) if _key(f["subject"], f["relation"]) == _key(s, r)]
        if any(f["object"].strip().lower() == o.lower() for f in same):
            for f in same:
                if f["object"].strip().lower() == o.lower():
                    f["last_confirmed"] = now
            continue
        if r.lower() in _SINGLE_VALUED:
            for f in same:
                if not any(f is a for a in added):
                    f["superseded_by"] = o
                    f["superseded_at"] = now
        fact = {"subject": s, "relation": r, "object": o,
                "first_mentioned": now, "last_confirmed": now, "superseded_by": None}
        out.append(fact)
        added.append(fact)
    # Over the cap, drop superseded history first, then the stalest active facts.
    if len(out) > _FACT_CAP:
        out.sort(key=lambda f: (f.get("superseded_by") is None, f["last_confirmed"]))
        out = out[-_FACT_CAP:]
    return out


async def refresh(
    old_summary: str,
    old_key_facts: List[str],
    user_message: str,
    assistant_message: str,
    turn_summary: str = "",
    old_facts: Optional[List[Dict]] = None,
) -> ProfileDelta:
    """Fold the latest exchange into the rolling summary + key facts."""
    facts = "\n".join(f"- {f}" for f in old_key_facts) or "(none yet)"
    triples = "\n".join(
        f"- {f['subject']} / {f['relation']} / {f['object']}" for f in active_facts(old_facts or [])
    ) or "(none yet)"
    prompt = (
        f"EXISTING rolling summary:\n{old_summary or '(none yet)'}\n\n"
        f"EXISTING key facts:\n{facts}\n\n"
        f"EXISTING current typed facts:\n{triples}\n\n"
        f"LATEST exchange:\nUser: {user_message}\n"
        f"Assistant: {assistant_message}\n"
        f"(analyzer turn summary: {turn_summary or 'n/a'})"
    )
    try:
        with trace.label("profile_updater"):
            # The fast model is a reasoning model: reasoning tokens count against
            # max_tokens, and a tight cap returns empty content.
            delta = await get_llm().astructured(
                [SystemMessage(content=_SYS), HumanMessage(content=prompt)],
                ProfileDelta,
                model=settings.groq_fast_model,
                max_tokens=2048,
            )
        # astructured() falls back to all-defaults on unparseable output; an empty
        # summary means that happened, so keep the old card instead of wiping it.
        if not delta.rolling_summary.strip() and old_summary:
            print("⚠ profile updater returned an empty card; keeping the old one")
            return ProfileDelta(rolling_summary=old_summary, key_facts=old_key_facts)
        if "key_facts" not in delta.model_fields_set:
            delta.key_facts = list(old_key_facts)  # omitted by the model ≠ "forget everything"
        return delta
    except Exception as e:  # noqa: BLE001
        print(f"⚠ profile updater error: {e}")
        # Fail safe: keep the old summary; never lose data on error.
        return ProfileDelta(rolling_summary=old_summary, key_facts=old_key_facts)


if __name__ == "__main__":
    t0, t1, t2 = datetime(2026, 1, 1), datetime(2026, 2, 1), datetime(2026, 3, 1)
    facts = merge_facts([], [FactTriple(subject="user", relation="attends", object="weekly therapy")], t0)
    assert len(active_facts(facts)) == 1
    # Re-stating the same fact only confirms it.
    facts = merge_facts(facts, [FactTriple(subject="User", relation="attends", object="Weekly therapy")], t1)
    assert len(facts) == 1 and facts[0]["last_confirmed"] == t1 and facts[0]["first_mentioned"] == t0
    # A changed object supersedes the old fact but keeps it on record.
    facts = merge_facts(facts, [FactTriple(subject="user", relation="attends", object="no therapy")], t2)
    assert len(facts) == 2
    assert facts[0]["superseded_by"] == "no therapy" and facts[0]["superseded_at"] == t2
    assert [f["object"] for f in active_facts(facts)] == ["no therapy"]
    # Multi-valued relations keep every value, across turns and within one turn.
    multi = merge_facts([], [FactTriple(subject="user", relation="conflict_with", object="father"),
                             FactTriple(subject="user", relation="conflict_with", object="boss")], t0)
    multi = merge_facts(multi, [FactTriple(subject="user", relation="conflict_with", object="sister")], t1)
    assert sorted(f["object"] for f in active_facts(multi)) == ["boss", "father", "sister"]
    # A single-valued relation stated twice in ONE turn keeps both (no sibling supersession).
    same_turn = merge_facts([], [FactTriple(subject="user", relation="works_at", object="a bakery"),
                                 FactTriple(subject="user", relation="works_at", object="a cafe")], t0)
    assert len(active_facts(same_turn)) == 2
    # Blank triples are ignored; unrelated facts coexist.
    facts = merge_facts(facts, [FactTriple(subject="user", relation="", object="x"),
                                FactTriple(subject="user", relation="works_at", object="a bakery")], t2)
    assert len(active_facts(facts)) == 2
    # Cap drops superseded history before active facts.
    many = [FactTriple(subject="user", relation=f"r{i}", object="v") for i in range(_FACT_CAP)]
    capped = merge_facts(facts, many, t2)
    assert len(capped) == _FACT_CAP and all(not f.get("superseded_by") for f in capped)
    # Malformed model output drops bad triples, keeps the rest of the delta.
    d = ProfileDelta(rolling_summary="s", facts=["user quit therapy", {"subject": "user"},
                                                 {"subject": "user", "relation": "attends", "object": "college"}])
    assert d.rolling_summary == "s" and len(d.facts) == 1
    assert ProfileDelta(rolling_summary="s", facts="nope").facts == []
    print("merge_facts: all checks passed")
