"""
Psychology AI Agent - FastAPI Entry Point.

Exposes the mental health support agent via REST API endpoints.
"""

import sys
import os

# Add current directory to path for module imports
_current_dir = os.path.dirname(os.path.abspath(__file__))
if _current_dir not in sys.path:
    sys.path.insert(0, _current_dir)

import uuid
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from core.agent import run_agent, get_agent, create_initial_state, MoodType, CrisisLevel
from core.config import settings
from core.llm import get_available_providers


# ============================================================================
# LIFESPAN & SETUP
# ============================================================================

# In-memory session store
sessions: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print("🧠 Psychology Agent Starting...")
    
    # Check available LLM providers
    try:
        providers = get_available_providers()
        if providers:
            from core.llm import get_router
            stats = get_router().pool.stats()
            print(f"✓ LLM provider: groq · {stats['total_keys']} key(s) in round-robin pool")
        else:
            print("⚠ No Groq keys available. Set GROQ_API_KEYS (comma-separated) in .env.")
    except Exception as e:
        print(f"⚠ Could not check providers: {e}")
    
    # Warm up the agent
    try:
        get_agent()
        print("✓ Agent initialized")
    except Exception as e:
        print(f"⚠ Agent initialization warning: {e}")

    # Preload the embedding model so the first chat isn't slow (best-effort).
    try:
        from rag.embeddings import get_embedding_model
        get_embedding_model().embed("warmup")
        print("✓ Embedding model preloaded")
    except Exception as e:
        print(f"⚠ Embedding preload skipped: {e}")

    print("✓ Server ready at http://localhost:8001")
    print("  Try: POST /chat with {\"message\": \"Hello\"}")
    
    yield
    
    # Shutdown
    print("👋 Psychology Agent shutting down...")


# ============================================================================
# FASTAPI APP
# ============================================================================

app = FastAPI(
    title="Psychology AI Agent",
    description="Empathetic mental health support chatbot powered by LangGraph",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    message: str = Field(..., min_length=1, max_length=5000, description="User message")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    response: str = Field(..., description="Agent's response")
    session_id: str = Field(..., description="Session ID for this conversation")
    mood: str = Field(..., description="Detected mood")
    crisis_level: str = Field(..., description="Detected crisis level")
    should_escalate: bool = Field(..., description="Whether professional escalation is recommended")
    requires_human: bool = Field(False, description="Whether a human professional should step in now")
    triage_action: str = Field("continue", description="Triage decision for this turn")
    triage_rationale: str = Field("", description="Why the triage agent chose this action")
    triage_confidence: float = Field(0.5, description="Triage agent confidence (0..1)")
    intent: str = Field("other", description="Detected user intent")
    is_sarcastic: bool = Field(False, description="Whether sarcasm was detected")
    clinical_categories: list = Field(default_factory=list, description="Possible clinical themes (triage only, not a diagnosis)")
    orchestration: dict = Field(default_factory=dict, description="Per-request multi-agent trace (agents/models/keys/latency)")


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str
    environment: str
    available_providers: list
    key_pool: dict = Field(default_factory=dict, description="Groq key-pool stats (total/available/cooling)")


class SessionInfo(BaseModel):
    """Response model for session info."""
    session_id: str
    turn_count: int


# ============================================================================
# ENDPOINTS
# ============================================================================

@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Health check endpoint."""
    try:
        provider_list = get_available_providers()
    except Exception:
        provider_list = []

    try:
        from core.llm import get_router
        pool_stats = get_router().pool.stats()
    except Exception:
        pool_stats = {}

    return HealthResponse(
        status="healthy",
        environment=settings.environment,
        available_providers=provider_list,
        key_pool=pool_stats,
    )


@app.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(request: ChatRequest):
    """
    Send a message and receive an empathetic response.
    
    The agent will:
    1. Analyze the emotional content of your message
    2. Check for crisis indicators  
    3. Generate a supportive, empathetic response
    """
    try:
        # Get or create session state
        session_id = request.session_id or str(uuid.uuid4())
        existing_state = sessions.get(session_id)
        
        # Run the agent
        result = await run_agent(
            message=request.message,
            session_id=session_id,
            existing_state=existing_state,
        )
        
        # Store updated state
        sessions[session_id] = result["state"]
        
        analysis = result.get("analysis", {})
        signals = analysis.get("signals", {})
        return ChatResponse(
            response=result["response"],
            session_id=session_id,
            mood=result["mood"],
            crisis_level=result["crisis_level"],
            should_escalate=result["should_escalate"],
            requires_human=result.get("requires_human", False),
            triage_action=result.get("triage_action", "continue"),
            triage_rationale=result.get("triage_rationale", ""),
            triage_confidence=result.get("triage_confidence", 0.5),
            intent=result.get("intent", "other"),
            is_sarcastic=bool(signals.get("is_sarcastic", False)),
            clinical_categories=signals.get("clinical_categories", []),
            orchestration=result.get("trace", {}),
        )
        
    except Exception as e:
        print(f"Error in chat: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"I'm having trouble responding right now: {str(e)}"
        )


@app.get("/session/{session_id}", response_model=SessionInfo, tags=["Session"])
async def get_session(session_id: str):
    """Get information about a conversation session."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    state = sessions[session_id]
    messages = state.get("messages", [])
    
    return SessionInfo(
        session_id=session_id,
        turn_count=len(messages) // 2,
    )


@app.delete("/session/{session_id}", tags=["Session"])
async def end_session(session_id: str):
    """End and clear a conversation session."""
    if session_id in sessions:
        del sessions[session_id]
        return {"message": "Session ended", "session_id": session_id}
    
    raise HTTPException(status_code=404, detail="Session not found")


@app.get("/rag/status", tags=["RAG"])
async def rag_status():
    """
    Check RAG (Retrieval-Augmented Generation) status.
    
    Returns information about Pinecone connection and vector count.
    """
    try:
        from rag.config import check_pinecone_status
        status = check_pinecone_status()
        return {
            "rag_enabled": status.get("index_exists", False),
            "pinecone_configured": status.get("configured", False),
            "pinecone_connected": status.get("connected", False),
            "vector_count": status.get("vector_count", 0),
        }
    except ImportError:
        return {
            "rag_enabled": False,
            "error": "RAG module not available"
        }
    except Exception as e:
        return {
            "rag_enabled": False,
            "error": str(e)
        }


@app.get("/", tags=["System"])
async def root():
    """Root endpoint with basic info."""
    return {
        "name": "Psychology AI Agent",
        "version": "0.2.0",
        "description": "Empathetic mental health support companion with RAG",
        "docs": "/docs",
        "endpoints": {
            "chat": "POST /chat - Send a message",
            "health": "GET /health - Check service health",
            "rag_status": "GET /rag/status - Check RAG/vector DB status",
        }
    }


# ============================================================================
# RUN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
    )
