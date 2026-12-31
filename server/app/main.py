"""
Psychology Agent - Backend API
FastAPI application entry point

Author: Vignesh (Backend Developer)
"""

import sys
if sys.platform.startswith("win"):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.api.v1 import auth, chat, users, appointments, admin, profile, consent, professionals, screeners, safety_plan, safety, skills, push, calls
from app.utils.database import connect_to_mongo, close_mongo_connection, get_database
from app.utils.http_guard import HttpGuard
from app.utils.utc_json import UTCJSONResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    # Startup
    print("🚀 Starting Psychology Backend...")
    await connect_to_mongo()
    print("✅ Connected to MongoDB")
    # Warn (don't crash) if the RAG vector store is unconfigured or empty — the
    # brain still runs, but the composer will be UNGROUNDED until data is ingested.
    try:
        import os
        import sys
        _brain_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "brain")
        if _brain_dir not in sys.path:
            sys.path.insert(0, _brain_dir)
        from rag.config import check_pinecone_status

        status = check_pinecone_status()
        if not status.get("configured"):
            print("⚠️  RAG: Pinecone not configured — responses will run UNGROUNDED. "
                  "Set PINECONE_API_KEY in .env.")
        elif not status.get("connected") or not status.get("index_exists"):
            print("⚠️  RAG: Pinecone configured but index unreachable/missing — "
                  "responses will run UNGROUNDED.")
        elif status.get("vector_count", 0) == 0:
            print("⚠️  RAG: vector store is EMPTY (0 vectors) — responses will run "
                  "UNGROUNDED. Run: cd server/brain && python -m rag.ingest_all")
        else:
            print(f"✅ RAG: {status.get('vector_count')} vectors indexed")
    except Exception as e:  # noqa: BLE001 - never block startup on RAG status
        print(f"⚠️  RAG status check skipped: {e}")

    # Building the local hybrid index (Chroma + BM25) and loading MiniLM + the
    # cross-encoder costs ~20-45s. Unwarmed, the FIRST user pays all of it. Do it
    # in the background so boot/health checks stay fast.
    async def _warm_retrieval():
        try:
            def _warm():
                # Warm BOTH retrieval paths. get_rag_context() only falls through to
                # the local index when Pinecone returns nothing, so warming via it
                # alone leaves the Chroma/BM25 build + cross-encoder load (~45s)
                # to ambush the first query Pinecone can't answer.
                from rag.retriever import get_rag_context
                from rag.local_index import get_local_index
                get_rag_context("feeling anxious and overwhelmed")
                get_local_index().get_context("feeling anxious and overwhelmed")

            await asyncio.to_thread(_warm)
            print("✅ Retrieval warmup done (components that failed to load are logged above)")
        except Exception as e:  # noqa: BLE001 - warmup is best-effort
            print(f"⚠️  Retrieval warmup skipped: {e}")

    from core.background import spawn  # brain/ is on sys.path by now (see app.services.brain)
    spawn(_warm_retrieval(), "retrieval warmup")

    # Open pooled TLS connections to Groq now (no tokens): a fresh connection costs
    # 0.2–1.9 s from here, and the first reply after a deploy would otherwise pay it.
    async def _warm_llm():
        try:
            from core.llm import get_llm
            await get_llm().warm()
        except Exception as e:  # noqa: BLE001
            print(f"⚠️  LLM connection warmup skipped: {e}")
    spawn(_warm_llm(), "llm warmup")
    # Handoff ladder: re-alert / fallback / expiry for open escalations (restart-safe).
    from app.services.handoff import run_sweeper
    sweeper = asyncio.create_task(run_sweeper())

    # The database may have been unreachable at boot. Without its indexes there is no unique
    # username and no "one active alert per chat": keep trying until one pass succeeds.
    async def _ensure_indexes():
        from app.utils import database
        delay = 30
        while not database.indexes_ok:
            await asyncio.sleep(delay)
            await database.create_indexes()
            delay = min(delay * 2, 600)
    spawn(_ensure_indexes(), "index retry")
    if settings.ENVIRONMENT == "production" and not (settings.VAPID_PRIVATE_KEY or settings.SMTP_HOST):
        print("🚨 No alert channel is configured (VAPID_* for push, SMTP_* for email). A crisis alert "
              "reaches only counsellors who have the dashboard open at that moment.")
    yield
    # Shutdown
    print("👋 Shutting down Psychology Backend...")
    sweeper.cancel()
    await close_mongo_connection()
    print("✅ Closed MongoDB connection")


_PROD = settings.ENVIRONMENT == "production"

# Initialize FastAPI app
app = FastAPI(
    title="Psychology Agent API",
    description="Mental Health Support Platform - Backend API",
    version="1.0.0",
    lifespan=lifespan,
    default_response_class=UTCJSONResponse,  # naive UTC datetimes → "...Z"
    # The full API map is no business of the public internet in production.
    docs_url=None if _PROD else "/docs",
    redoc_url=None if _PROD else "/redoc",
    openapi_url=None if _PROD else "/openapi.json",
)

# Body cap + security headers. Added before CORS so CORS stays outermost and a 413
# still carries Access-Control-* headers the browser needs to read it.
app.add_middleware(HttpGuard)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check endpoint
@app.get("/")
async def root():
    """Root endpoint - Health check"""
    return {
        "status": "healthy",
        "service": "Psychology Backend API",
        "version": "1.0.0",
        "message": "Welcome to Psychology Agent API - Mental Health Support Platform"
    }


@app.get("/health")
async def health_check():
    """Liveness + an honest DB probe. Always 200: Render restarts an instance whose
    health check fails, and a cold restart can't fix an Atlas outage."""
    try:
        await asyncio.wait_for(get_database().command("ping"), timeout=2)
        db = "connected"
    except Exception:  # noqa: BLE001
        db = "unreachable"
    return {
        "status": "healthy" if db == "connected" else "degraded",
        "environment": settings.ENVIRONMENT,
        "database": db,
    }


# Include routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])
app.include_router(chat.router, prefix="/api/v1/chat", tags=["Chat"])
app.include_router(push.router, prefix="/api/v1/push", tags=["Push"])
app.include_router(appointments.router, prefix="/api/v1/appointments", tags=["Appointments"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["Admin"])
app.include_router(profile.router, prefix="/api/v1/profile", tags=["Profile"])
app.include_router(consent.router, prefix="/api/v1/consent", tags=["Consent"])
app.include_router(professionals.router, prefix="/api/v1/professionals", tags=["Professionals"])
app.include_router(screeners.router, prefix="/api/v1/screeners", tags=["Screeners"])
app.include_router(safety_plan.router, prefix="/api/v1/safety-plan", tags=["Safety Plan"])
app.include_router(safety.router, prefix="/api/v1/safety", tags=["Safety Audit"])
app.include_router(skills.router, prefix="/api/v1/skills", tags=["Skills"])
app.include_router(calls.router, prefix="/api/v1/calls", tags=["Calls"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )


