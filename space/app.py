"""Aria — Hugging Face Space demo (Gradio).

Runs the same multi-agent brain as the full app (server/brain), in-process, with no
database, login or clinician dashboard. Conversation state lives in the browser tab.
Needs the GROQ_API_KEYS (or GROQ_API_KEY) Space secret.
"""
import os
import sys
import uuid

try:  # ZeroGPU Spaces must import `spaces` before torch and declare one @spaces.GPU function
    import spaces
except ImportError:  # running locally
    spaces = None

os.environ.setdefault("ENABLE_TRACE", "false")  # trace audit rows go to MongoDB; there is none here
sys.path.insert(0, os.environ.get("BRAIN_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "brain")))

import gradio as gr  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from core.agent import create_initial_state, run_agent  # noqa: E402
from rag.local_index import get_local_index  # noqa: E402

# Build the retrieval index (BM25 + Chroma embeddings) before serving, so the first
# visitor doesn't wait. ponytail: rebuilt on every restart (Space disk is ephemeral).
get_local_index()._ensure_ready()

if spaces:
    @spaces.GPU
    def _gpu_probe():  # never called: Aria runs on CPU and calls Groq. ponytail: exists only to pass the ZeroGPU startup check
        return None

BANNER = """# Aria — research demo
A multi-agent mental-health support assistant (LangGraph + Groq). **This is a research demo, not a
care service: no clinician is monitoring this page.** If you are in danger, call **Tele-MANAS
14416** or **112** (India), or your local emergency number."""

ESCALATED_NOTE = ("\n\n---\n*Demo note: in the full app this conversation would now be handed to an "
                  "on-call clinician. Nobody is monitoring this demo — please use the helplines above.*")


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return " ".join(c.get("text", "") for c in content if isinstance(c, dict))  # multimodal blocks


async def respond(message, history, risk_mentions, session_id):
    prior = [(HumanMessage if m["role"] == "user" else AIMessage)(content=_text(m["content"]))
             for m in history[-20:]]
    state = create_initial_state(session_id)
    state["messages"] = prior
    state["turn_count"] = sum(isinstance(m, HumanMessage) for m in prior)
    state["region"] = "india"
    # Graduated care (engage → engage → escalate) counts ideation turns; the app keeps
    # this on the profile, the demo keeps it per tab.
    state["prior_risk_mentions"] = risk_mentions
    r = await run_agent(message, existing_state=state)
    reply = r["response"]
    if r.get("risk_stage"):
        risk_mentions += 1
    if r.get("should_escalate") or r.get("requires_human"):
        reply += ESCALATED_NOTE
    info = {k: r.get(k) for k in ("mood", "crisis_level", "risk_stage", "triage_action", "intent", "should_escalate")}
    return reply, risk_mentions, info


with gr.Blocks(title="Aria — research demo") as demo:
    gr.Markdown(BANNER)
    risk = gr.State(0)
    sid = gr.State(lambda: str(uuid.uuid4()))
    with gr.Accordion("What the agents decided (last turn)", open=False, render=False) as acc:
        info = gr.JSON(label=None)
    gr.ChatInterface(respond, additional_inputs=[risk, sid], additional_outputs=[risk, info])
    acc.render()

if __name__ == "__main__":
    demo.launch()
