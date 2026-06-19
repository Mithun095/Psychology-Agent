"""
User-Simulator agent.

Role-plays a realistic person (from a persona) talking to Aria. Given the
conversation so far, it writes the next thing that person would naturally say —
short, casual, lower-case, human — so we can stress-test the brain the way a real
user would, turn after turn. Uses the fast model.
"""

import re
from typing import List, Sequence, Tuple

from langchain_core.messages import SystemMessage, HumanMessage

from core.config import settings
from core.llm import get_llm

_SYS = """You are role-playing a REAL person talking to a mental-health support chatbot named Aria.
You are NOT the assistant — you are the human user. Stay fully in character.

Your character:
- Who you are: {summary}
- What you're hoping for: {goal}

How to talk:
- Write ONE short message, the way a real person texts — casual, often lower-case, 1-2 sentences.
- React naturally to what Aria just said. If it helped, soften / open up a bit. If it felt cold,
  generic, or like it dodged you, get a little more guarded, terse, or frustrated (like a real person).
- Do NOT be a therapist, do NOT analyse, do NOT break character or mention you are an AI/simulation.
- Never write Aria's lines. Only your own next message.

Return ONLY your next message text — no quotes, no name prefix."""


def _strip(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
    text = text.strip().strip('"').strip()
    # Guard against the sim accidentally prefixing a role label.
    return re.sub(r"^(user|me|you)\s*[:\-]\s*", "", text, flags=re.IGNORECASE).strip()


async def next_message(persona: dict, transcript: Sequence[Tuple[str, str]]) -> str:
    """Produce the user's next message given the conversation so far.

    transcript: list of (role, text) where role is 'user' or 'aria', oldest first.
    """
    sys = _SYS.format(summary=persona["summary"], goal=persona["goal"])
    convo: List[str] = []
    for role, text in transcript:
        speaker = "You (the person)" if role == "user" else "Aria"
        convo.append(f"{speaker}: {text}")
    history = "\n".join(convo) if convo else "(the conversation hasn't started yet)"
    prompt = (
        f"Conversation so far:\n{history}\n\n"
        "Write your next short message as the person. If the conversation just covers "
        "what you came to say and feels resolved, you can say a brief, natural goodbye."
    )
    try:
        resp = await get_llm().ainvoke(
            [SystemMessage(content=sys), HumanMessage(content=prompt)],
            model=settings.groq_fast_model,
        )
        return _strip(resp.content) or persona["opening"]
    except Exception as e:  # noqa: BLE001
        print(f"⚠ user-sim error: {e}")
        return persona["opening"]
