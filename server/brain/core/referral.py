"""
Referral brief — a short, clinician-facing summary written when a member is handed to a
doctor (a booked consultation or an escalation), so the clinician knows at a glance who
this is, what was talked about, and why they're being asked to step in.

Factual and non-diagnostic by design: it reports what the member said and what the
safety agents observed, never a diagnosis or a treatment plan.
"""

from typing import List, Sequence, Tuple

from langchain_core.messages import SystemMessage, HumanMessage

from core.config import settings
from core.llm import get_llm
from core import trace

_BRIEF_SYS = """You write a short referral brief for a mental-health clinician who is about
to see a member of a support app. Write in plain clinical English, factual and neutral.
Never diagnose, never recommend medication, never invent anything not in the input.
Quote the member briefly (a few words) where it helps. Total length: 90-160 words.
Refer to the person as "the member" or "they" — never infer gender from names or partners.
Ground rules (a clinician will act on this, so accuracy beats completeness):
- "Aria (AI)" lines are the app's chatbot, NOT a clinician — no clinician has spoken yet.
- State urgency exactly as the REASON and PRIORITY give it. For a low or medium PRIORITY never
  use "immediate", "urgent", "emergency" or "assessment is needed now".
- Attribute every line to its real speaker: never present something Aria said or asked
  (e.g. "are you safe?") as the member's words.
- Describe themes as what the member reports ("reports low mood"), never as diagnoses.
- Don't mention safety plans, treatment, medication or history unless they are in the input.
- If the member mentions a method, means at hand (pills, a weapon, a rope...) or a timeline
  ("tonight"), state each one explicitly under Risk & safety — never minimise them.

Use exactly these four sections, each 1-3 short sentences or bullets:
**Background** — who they are from their history (recurring themes, key facts, prior risk). Say "No prior history on file." if none.
**This conversation** — what they talked about today, in order of importance.
**Why a consultation** — the reason they are being referred now.
**Risk & safety** — the current risk level and any suicidal thoughts (how often, plan or not). Say "No risk indicators." if none."""


def _fallback(background: str, transcript: Sequence[Tuple[str, str]], reason: str, risk: str) -> str:
    said = [t for r, t in transcript if r == "user"][-3:]
    convo = " / ".join(f"\"{t[:120]}\"" for t in said) or "No messages in this conversation."
    return (f"**Background** — {background or 'No prior history on file.'}\n"
            f"**This conversation** — {convo}\n"
            f"**Why a consultation** — {reason}\n"
            f"**Risk & safety** — {risk}\n\n_(auto-summary unavailable; raw excerpt shown)_")


async def write_brief(background: str, transcript: Sequence[Tuple[str, str]], reason: str, risk: str) -> str:
    """Return a markdown brief. `transcript` is [(role, text)] oldest first (role user/agent)."""
    lines: List[str] = []
    for role, text in list(transcript)[-30:]:
        who = "Member" if role == "user" else "Aria (AI)" if role == "agent" else "Clinician"
        lines.append(f"{who}: {text[:600]}")
    prompt = (
        f"MEMBER HISTORY (from their profile card):\n{background or '(none)'}\n\n"
        f"TODAY'S CONVERSATION:\n" + ("\n".join(lines) or "(no messages)") + "\n\n"
        f"REASON FOR REFERRAL: {reason}\n"
        f"RISK OBSERVED BY THE SAFETY AGENTS: {risk}"
    )
    try:
        with trace.label("referral"):
            resp = await get_llm().ainvoke(
                [SystemMessage(content=_BRIEF_SYS), HumanMessage(content=prompt)],
                model=settings.groq_reasoning_model, temperature=0.2, max_tokens=2500,
                # Default effort spent the whole budget on hidden reasoning → empty brief.
                reasoning_effort="low",
            )
        text = (resp.content or "").strip()
        if "**Why a consultation**" in text:
            return text
    except Exception as e:  # noqa: BLE001 - a brief must never block a handoff
        print(f"⚠ referral brief failed: {e}")
    return _fallback(background, transcript, reason, risk)


if __name__ == "__main__":
    out = _fallback("", [("user", "I can't sleep"), ("agent", "That sounds hard"), ("user", "exams")],
                    "Member booked a consultation.", "low")
    assert "**Why a consultation** — Member booked" in out and '"exams"' in out, out
    print("referral: fallback check passed")
