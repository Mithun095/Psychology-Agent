from pydantic import BaseModel, Field, ConfigDict
from langchain_core.messages import SystemMessage, HumanMessage
from core.llm import get_llm
from core.config import settings
from core import trace

class Verification(BaseModel):
    """Supervisor verification result."""
    model_config = ConfigDict(extra="ignore")

    passed: bool = Field(description="True if the graph execution is correct and needs no replanning")
    target_node: str = Field(description="Which node needs replanning: 'triage', 'respond', or 'none'", default="none")
    feedback: str = Field(description="Specific feedback on what to fix")
    checked: bool = Field(default=True, description="False if the LLM call failed and this is a fail-open default, not a real check")

_SUPERVISOR_SYS = """You are the orchestration supervisor in a multi-agent mental-health system.
Your job is to verify the execution of the graph: did the chosen triage action and the drafted reply properly address the detected clinical signals?
- If there's a crisis signal but the triage action didn't escalate, target 'triage'.
- If triage is correct but the reply ignores the clinical themes or triage action, target 'respond'.
- If everything aligns, passed=true.

Return JSON with "passed" (bool), "target_node" ('triage', 'respond', or 'none'), and "feedback" (string)."""

async def verify_execution(analysis_dict: dict, triage_action: str, reply: str) -> Verification:
    """Verify if the graph execution was sound."""
    prompt = (
        f"Analysis: {analysis_dict}\n"
        f"Selected Triage Action: {triage_action}\n"
        f"Drafted Reply: {reply}\n"
    )
    try:
        with trace.label("supervisor"):
            return await get_llm().astructured(
                [SystemMessage(content=_SUPERVISOR_SYS), HumanMessage(content=prompt)],
                Verification,
                model=settings.groq_critic_model,
                # groq_critic_model is a verbose reasoner (long <think> block before the
                # answer) — the default max_tokens truncated it mid-thought.
                max_tokens=3072,
            )
    except Exception as e:
        print(f"⚠ supervisor error: {e}")
        return Verification(passed=True, target_node="none", feedback="", checked=False)
