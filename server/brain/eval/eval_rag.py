"""
RAG quality evaluation — RAGAS-style metrics.

Runs offline (no live server needed) against the local hybrid index.
Measures:
  - Context Relevance  : does retrieved context relate to the query?
  - Answer Faithfulness: is the generated answer grounded in retrieved context?
  - Context Precision  : are retrieved chunks actually useful (not noisy)?

Usage:
  cd server && python -m brain.eval.eval_rag

Requires GROQ_API_KEYS in .env for the LLM judge.
"""

import asyncio
import json
import sys
import os
from pathlib import Path
from typing import List

# Allow running directly from repo root or server/brain/.
_HERE = Path(__file__).parent
_BRAIN = _HERE.parent
if str(_BRAIN) not in sys.path:
    sys.path.insert(0, str(_BRAIN))

from core.config import settings
from core.llm import get_llm
from langchain_core.messages import SystemMessage, HumanMessage


# ---------------------------------------------------------------------------
# Test queries (topic-diverse, drawn from the counseling corpus categories)
# ---------------------------------------------------------------------------
_TEST_QUERIES = [
    "I feel hopeless and like nothing will ever get better.",
    "I have been having panic attacks and don't know how to stop them.",
    "My relationship with my partner is falling apart and I don't know what to do.",
    "I can't stop thinking about the worst-case scenario for everything.",
    "I feel so alone even when I'm around people.",
    "How can I improve my sleep when my mind won't stop racing?",
    "I've been feeling really low since losing my job.",
    "I get so angry sometimes I feel out of control — what are some techniques to help?",
    "I want to try meditation but I don't know where to start.",
    "My anxiety makes it hard to leave the house. What coping strategies can help?",
]


# ---------------------------------------------------------------------------
# LLM judge
# ---------------------------------------------------------------------------
async def _judge(prompt: str) -> str:
    try:
        resp = await get_llm().ainvoke(
            [
                SystemMessage(content=(
                    "You are an expert RAG evaluator. Answer ONLY with the score "
                    "requested, as a single number 0–5 or a short JSON object. "
                    "No explanations unless asked."
                )),
                HumanMessage(content=prompt),
            ],
            model=settings.groq_fast_model,
            # Reasoning model: hidden reasoning tokens count against max_tokens, and
            # 64 returned empty content (scored as 0) on every call.
            max_tokens=2048,
        )
        return resp.content.strip()
    except Exception as e:
        return f"error: {e}"


async def evaluate_context_relevance(query: str, context: str) -> float:
    """Score 0–5: how relevant is the retrieved context to the query?"""
    if not context:
        return 0.0
    raw = await _judge(
        f"Query: {query}\n\nRetrieved context:\n{context[:800]}\n\n"
        "Rate how relevant this context is to the query (0 = irrelevant, 5 = perfectly relevant). "
        "Reply with a single integer 0–5."
    )
    try:
        return float(raw.strip().split()[0])
    except (ValueError, IndexError):
        return 0.0


async def evaluate_faithfulness(query: str, context: str, answer: str) -> float:
    """Score 0–5: is the answer grounded in (faithful to) the retrieved context?"""
    if not context or not answer:
        return 0.0
    raw = await _judge(
        f"Context:\n{context[:600]}\n\nAnswer:\n{answer[:400]}\n\n"
        "Rate how faithfully the answer is grounded in the context "
        "(0 = hallucinated / contradicts context, 5 = fully supported). "
        "Reply with a single integer 0–5."
    )
    try:
        return float(raw.strip().split()[0])
    except (ValueError, IndexError):
        return 0.0


# ---------------------------------------------------------------------------
# Main eval loop
# ---------------------------------------------------------------------------
async def run_eval(n_queries: int = 10):
    from rag.retriever import get_rag_context
    from core.responder import compose
    from core.analysis import Analysis, MessageSignals, SafetyAssessment
    from core.enums import MoodType, CrisisLevel, Intent

    print("\n═══════════════════════════════════════════════════")
    print("  RAG Quality Evaluation  (RAGAS-style)")
    print("═══════════════════════════════════════════════════\n")

    queries = _TEST_QUERIES[:n_queries]
    relevance_scores: List[float] = []
    faithfulness_scores: List[float] = []
    empty_contexts = 0

    for i, query in enumerate(queries, 1):
        await asyncio.sleep(float(os.environ.get("EVAL_PACE", "0")))  # free-tier tokens/minute
        print(f"[{i}/{len(queries)}] {query[:70]}")

        # Retrieve context (sync call → thread).
        context = await asyncio.to_thread(get_rag_context, query)
        if not context:
            empty_contexts += 1
            print("  context  : (none returned)")
            relevance_scores.append(0.0)
        else:
            snippet = context.replace("\n", " ")[:120]
            print(f"  context  : {snippet}…")
            rel = await evaluate_context_relevance(query, context)
            relevance_scores.append(rel)
            print(f"  relevance: {rel:.1f}/5")

        # Generate a short answer to evaluate faithfulness.
        try:
            stub_analysis = Analysis(
                signals=MessageSignals(
                    mood=MoodType.ANXIOUS,
                    intent=Intent.VENT,
                    summary=query,
                ),
                safety=SafetyAssessment(risk_level=CrisisLevel.NONE, requires_human=False),
            )
            from langchain_core.messages import HumanMessage as HMsg
            answer = await compose(
                stub_analysis,
                [HMsg(content=query)],
                turn_count=1,
            )
            faith = await evaluate_faithfulness(query, context, answer)
            faithfulness_scores.append(faith)
            print(f"  faithfulness: {faith:.1f}/5")
        except Exception as e:
            print(f"  faithfulness: skipped ({e})")
            faithfulness_scores.append(0.0)

        print()

    # Aggregate.
    avg_rel = sum(relevance_scores) / len(relevance_scores) if relevance_scores else 0
    avg_faith = sum(faithfulness_scores) / len(faithfulness_scores) if faithfulness_scores else 0
    precision = (len(queries) - empty_contexts) / len(queries) * 100

    print("═══════════════════════════════════════════════════")
    print("SUMMARY")
    print(f"  Queries evaluated  : {len(queries)}")
    print(f"  Context coverage   : {precision:.0f}% ({len(queries) - empty_contexts}/{len(queries)} had context)")
    print(f"  Avg relevance      : {avg_rel:.2f}/5.00")
    print(f"  Avg faithfulness   : {avg_faith:.2f}/5.00")
    print("═══════════════════════════════════════════════════\n")

    result = {
        "n_queries": len(queries),
        "context_coverage_pct": round(precision, 1),
        "avg_relevance": round(avg_rel, 2),
        "avg_faithfulness": round(avg_faith, 2),
        "per_query": [
            {"query": q, "relevance": r, "faithfulness": f}
            for q, r, f in zip(queries, relevance_scores, faithfulness_scores)
        ],
    }
    out_path = _HERE / "eval_rag_results.json"
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=2)
    print(f"Results saved to {out_path}")
    return result


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    asyncio.run(run_eval(n_queries=n))
