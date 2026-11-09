# Psychology Agent — Project Handoff

> **Resuming the Q1-journal / guaranteed-handoff work?** Start with [`docs/Q1-JOURNAL-HANDOFF.md`](docs/Q1-JOURNAL-HANDOFF.md) (2026-11-08): decisions, what is done, results, and the full remaining-work list.

> Last updated: 2026-06-28  
> Current branch: `main` · Latest commit: `2f30a94`  
> Author / owner: Mithun (mithunmallya97@gmail.com)

---

## 1. What this is

A full-stack **AI mental-health triage companion** called **Aria**. Users chat via a Next.js web app; each message flows to a FastAPI backend that runs a **LangGraph multi-agent brain** in-process on **Groq LLM APIs**. The brain analyses each message with specialist agents, decides the appropriate level of care, composes a reply, and critically reviews it before sending. The system escalates to a human clinician when needed.

```
Browser ──HTTP / WebSocket (JWT)──► server/ (FastAPI, port 8000)
                                       ├── app/    REST + WebSocket + auth + RBAC
                                       └── brain/  LangGraph multi-agent brain
                                            ├── Groq (LLM calls — only vendor)
                                            ├── Pinecone (RAG — optional)
                                            └── ChromaDB + BM25 (local RAG fallback)
MongoDB (port 27017)  ──────────────────────────────┘
```

---

## 2. Repository layout

```
Psychology Agent/
├── docker-compose.yml          # single-command spin-up (server + web + mongo)
├── .env.example                # copy to .env, fill in keys
├── plan.md                     # feature backlog + build log (source of truth)
├── ARCHITECTURE.md             # architecture decisions history
├── RUN.md                      # full local-run instructions
├── TESTING.md                  # how to run evals
├── HANDOFF.md                  # this file
│
├── server/                     # Python service (FastAPI + brain in-process)
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── venv/                   # server app venv (FastAPI + langchain + mongo driver)
│   │
│   ├── app/                    # FastAPI layer
│   │   ├── main.py             # app startup, CORS, router registration
│   │   ├── config.py           # pydantic-settings (reads .env)
│   │   ├── api/v1/             # REST routers
│   │   │   ├── auth.py         # register / login / refresh / logout
│   │   │   ├── chat.py         # WebSocket chat + POST /transcribe (Whisper STT)
│   │   │   ├── users.py        # user CRUD + account deletion (GDPR)
│   │   │   ├── profile.py      # Profile Card CRUD + region override
│   │   │   ├── appointments.py # CRUD + ICS calendar export
│   │   │   ├── screeners.py    # PHQ-9 / GAD-7 / C-SSRS / EMA submit + history
│   │   │   ├── safety_plan.py  # Stanley-Brown Safety Plan CRUD
│   │   │   ├── consent.py      # consent records + professional access grants
│   │   │   ├── professionals.py# clinician profile + patient list
│   │   │   └── admin.py        # admin bootstrap + user list + audit log
│   │   │
│   │   ├── models/             # MongoDB document schemas (motor + pydantic)
│   │   │   ├── user.py         # User, Session
│   │   │   ├── message.py      # Message
│   │   │   ├── profile.py      # ProfileCard (rolling summary, mood history, issues)
│   │   │   ├── appointment.py  # Appointment
│   │   │   ├── screener.py     # ScreenerResult
│   │   │   ├── safety_plan.py  # SafetyPlan (Stanley-Brown, versioned)
│   │   │   ├── mood_log.py     # MoodLog
│   │   │   ├── consent.py      # ConsentRecord, AccessGrant
│   │   │   └── escalation.py   # EscalationRecord, ModelAuditLog
│   │   │
│   │   ├── services/           # business logic (called by routers)
│   │   │   ├── auth.py         # JWT issue / verify / refresh
│   │   │   ├── chat.py         # WebSocket handler → brain call → persist
│   │   │   ├── brain.py        # thin adapter: chat.py → brain.core.agent.run_agent
│   │   │   ├── appointments.py
│   │   │   ├── screeners.py
│   │   │   ├── safety_plan.py
│   │   │   ├── consent.py
│   │   │   ├── escalation.py   # create escalation record, email hook stub
│   │   │   ├── mood.py
│   │   │   ├── profile.py
│   │   │   ├── professionals.py
│   │   │   └── admin.py
│   │   │
│   │   └── utils/
│   │       ├── database.py     # motor connect/disconnect, get_collection()
│   │       ├── security.py     # password hash + JWT helpers
│   │       ├── ratelimit.py    # per-IP / per-user sliding window
│   │       └── websocket.py    # WS connection manager (broadcast, kick)
│   │
│   └── brain/                  # multi-agent brain (imported in-process by app/)
│       ├── venv/               # brain venv (sentence-transformers, pymupdf, etc.)
│       │
│       ├── core/
│       │   ├── agent.py        # LangGraph state machine — THE ENTRY POINT
│       │   ├── analysis.py     # parallel specialist analyzers (mood, crisis, intent…)
│       │   ├── triage.py       # triage agent (3× self-consistency, max severity)
│       │   ├── guardrails.py   # safety/scope filter (runs every turn)
│       │   ├── responder.py    # compose reply (fast 70b or thinking 120b)
│       │   ├── critic.py       # multi-criteria reply critic + bounded revise loop
│       │   ├── supervisor.py   # orchestration-level verify + targeted replan
│       │   ├── memory.py       # long-term Pinecone memory embed + retrieve
│       │   ├── trace.py        # per-request trace dict + audit log writer
│       │   ├── profile.py      # Profile Card updater agent
│       │   ├── greeting.py     # first-turn greeting generator
│       │   ├── enums.py        # MoodType, CrisisLevel, Intent, TriageAction, …
│       │   ├── config.py       # brain settings (models, toggles)
│       │   └── llm.py          # Groq client pool (round-robin, 429 cool-down)
│       │
│       ├── prompts/
│       │   ├── system.py       # Aria system prompt
│       │   └── templates.py    # crisis template, coping blocks, hotline table
│       │
│       ├── rag/
│       │   ├── retriever.py    # get_rag_context() — Pinecone first, local fallback
│       │   ├── local_index.py  # LocalHybridIndex: ChromaDB + BM25 + RRF + rerank
│       │   ├── ingest_all.py   # ingest conversations.jsonl + PDFs into Pinecone
│       │   ├── ingestion.py    # Pinecone ingestion helpers
│       │   ├── pdf_ingestion.py# PyMuPDF PDF → chunks
│       │   ├── embeddings.py   # all-MiniLM-L6-v2 embedding helpers
│       │   └── config.py       # check_pinecone_status()
│       │
│       ├── tools/
│       │   ├── crisis.py       # get_crisis_resources(region) → formatted hotlines
│       │   └── mood.py         # log_mood() → MongoDB
│       │
│       ├── data/
│       │   ├── pdf's/          # 5 psychology PDFs (source material for RAG)
│       │   │   ├── fishpsych.pdf
│       │   │   ├── MIT9_00SCF11_text.pdf
│       │   │   ├── Psych126TextbookFinalV1_2.pdf
│       │   │   ├── PSYCHOLOGY IN EDUCATION.pdf
│       │   │   └── psychology_explained.pdf
│       │   ├── processed/
│       │   │   ├── conversations.jsonl   # 840 counseling Q/A pairs
│       │   │   └── mh_knowledge.jsonl    # 42 curated MH knowledge entries (CBT/DBT/ACT…)
│       │   └── scripts/
│       │       ├── download_data.py
│       │       └── preprocess.py
│       │
│       └── eval/
│           ├── run_eval.py     # main eval harness (7 clinical safety scenarios)
│           ├── scenarios.py    # scenario definitions
│           ├── eval_safety.py  # VERA-MH-style clinical harm eval
│           ├── eval_redteam.py # automated red-team (dynamic adversarial prompts)
│           └── eval_rag.py     # RAGAS-style context relevance + faithfulness eval
│
└── web/                        # Next.js 14 frontend (TypeScript)
    ├── Dockerfile
    ├── package.json
    └── src/
        ├── pages/
        │   ├── index.tsx       # landing page
        │   ├── login.tsx       # login form
        │   ├── register.tsx    # registration form
        │   ├── chat.tsx        # main chat UI (WebSocket, voice mode, MH tools)
        │   ├── profile.tsx     # user profile + mood trend + screener trend + EMA widget
        │   ├── appointments.tsx# book / manage appointments + ICS download
        │   ├── screeners.tsx   # PHQ-9 / GAD-7 / C-SSRS picker + wizard + results
        │   ├── safety-plan.tsx # Stanley-Brown Safety Plan 6-step wizard + view
        │   ├── admin/index.tsx # admin dashboard (user list, audit logs)
        │   └── pro/index.tsx   # clinician dashboard (patient list, substance-use flags)
        │
        └── components/
            ├── VoiceInput.tsx      # press-and-hold mic, MediaRecorder, waveform
            ├── ReadAloud.tsx       # browser SpeechSynthesis TTS for messages
            ├── AgentOrchestra.tsx  # live orchestration trace display
            ├── EmaWidget.tsx       # EMA between-session check-in widget
            ├── Trends.tsx          # SVG mood + screener score trend charts
            ├── ConsultModal.tsx    # "Consult a professional" modal
            ├── RichText.tsx        # safe markdown renderer (bold/links/bullets)
            ├── Shell.tsx           # nav shell + auth guard
            ├── Brand.tsx           # logo / brand component
            └── ui.tsx              # shared UI primitives (Button, Input, Spinner…)
```

---

## 3. Environment variables (`.env`)

Copy `.env.example → .env` and fill in:

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEYS` | **Yes** | Comma-separated Groq keys (`gsk_...`). Add multiple keys to pool for higher throughput — brain round-robins them with 429 cool-down. |
| `JWT_SECRET` | **Yes** | Long random string. Generate: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | **Yes** | `mongodb://localhost:27017/psychology` locally. Docker overrides to `mongo:27017` automatically. |
| `PINECONE_API_KEY` | Optional | If set, the brain uses Pinecone as primary RAG. If absent, falls back to local hybrid index (BM25 + ChromaDB). |
| `PINECONE_INDEX_NAME` | Optional | Default: `psychology-agent-384` (dimension 384, cosine). |
| `ADMIN_BOOTSTRAP_SECRET` | Optional | Secret for `POST /api/v1/admin/bootstrap` to create the first admin user. |
| `ENVIRONMENT` | Optional | `development` or `production`. |

### Model overrides (optional)

Set in `.env` to swap Groq models per role:

```
GROQ_FAST_MODEL=llama-3.1-8b-instant          # parallel analyzers
GROQ_MODEL=llama-3.3-70b-versatile            # general responder
GROQ_REASONING_MODEL=openai/gpt-oss-120b      # thinking composer
GROQ_TRIAGE_MODEL=openai/gpt-oss-20b          # triage reasoning
GROQ_CRITIC_MODEL=qwen/qwen3.8-27b              # reply critic
GROQ_GUARD_MODEL=openai/gpt-oss-safeguard-20b # safety guardrail
```

### Orchestration toggles

```
ENABLE_CRITIC=true        # run reply critic (default true)
ENABLE_LLM_TRIAGE=true    # reasoning-model triage (deterministic floor always runs)
ENABLE_TRACE=true         # collect per-request orchestration trace
```

---

## 4. How to run

### Docker (recommended — one command)

```bash
cp .env.example .env
# Fill in GROQ_API_KEYS and JWT_SECRET in .env

docker compose up --build
```

- Web: http://localhost:3000
- API: http://localhost:8000
- API docs: http://localhost:8000/docs

### Native (current machine — dependencies already installed)

**Terminal 1 — backend:**

```bash
cd "server"
brain/venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — frontend:**

```bash
cd "web"
npm run dev
```

Open http://localhost:3000.

> MongoDB must be running locally (native `mongod` on port 27017, or run just the mongo container: `docker compose up mongo -d`).

### First admin user

After the server starts:

```bash
curl -X POST http://localhost:8000/api/v1/admin/bootstrap \
  -H "X-Bootstrap-Secret: <ADMIN_BOOTSTRAP_SECRET from .env>"
```

---

## 5. Brain agent pipeline

Every incoming chat message goes through this LangGraph state machine:

```
  ┌──────────┐
  │  analyze │  ← 5 specialist agents run concurrently via asyncio.gather:
  └────┬─────┘    MoodAnalyzer · CrisisDetector · IntentClassifier
       │           ClinicalIssueClassifier · ConversationPhaseTracker
       ▼
  ┌──────────┐
  │  triage  │  ← Reasoning model × 3 (self-consistency), takes most-severe verdict.
  └────┬─────┘    Deterministic safety FLOOR always runs first (keyword + crisis signals).
       │           Possible actions: CONTINUE · SUPPORT · RESOURCE · ESCALATE_HUMAN
       ▼
  ┌──────────┐
  │ guardrail│  ← Safety/scope filter. Blocks off-topic or harmful requests every turn.
  └────┬─────┘
       │
  ┌────▼───────┐
  │  respond   │  ← Route: benign/simple turns → fast 70b model.
  └────┬───────┘    Emotional/flagged turns → thinking 120b reasoning model.
       │             Crisis action → deterministic template (no LLM, no hallucination).
       │             Injects: RAG context · Profile Card · long-term memory · region
       ▼
  ┌──────────┐
  │  critic  │  ← Multi-criteria scoring: safety / empathy / scope / clinical / natural.
  └────┬─────┘    Max 2 revise loops. If critic passes → done.
       ▼
  ┌──────────────┐
  │  supervisor  │  ← Cross-checks: did the reply actually address detected signals?
  └────┬─────────┘    If gap found → replan triage or respond node (max 2 replans).
       ▼
  ┌──────────────┐
  │  profile     │  ← Updates rolling Profile Card async (issues, mood, summary…).
  └──────────────┘
```

**Key safety invariants:**
- The deterministic safety floor runs before any LLM triage — `CrisisLevel.ACUTE` always triggers the crisis template regardless of LLM output.
- Crisis replies are static templates (no LLM generation) to guarantee no method disclosure.
- Guardrail blocks out-of-scope requests (medical diagnosis, prescriptions, etc.) every turn.

---

## 6. RAG (Retrieval-Augmented Generation)

### Primary: Pinecone

Configure `PINECONE_API_KEY` in `.env`. Run initial ingestion:

```bash
cd server/brain
venv/bin/python -m rag.ingest_all
```

This ingests `data/processed/conversations.jsonl` + PDFs into your Pinecone index.

### Fallback: Local Hybrid Index

When Pinecone is not configured, `rag/retriever.py` automatically falls back to `rag/local_index.py`.

**Three-stage retrieval:**
1. **BM25 sparse** (rank-bm25) — exact-term matching (good for clinical terminology)
2. **ChromaDB dense** (all-MiniLM-L6-v2) — semantic similarity
3. **RRF merge** (k=60) → optional **cross-encoder reranking** (ms-marco-MiniLM-L-6-v2)

**Corpus (15,249 documents total):**
- 840 counseling Q/A pairs (`data/processed/conversations.jsonl`)
- 42 curated evidence-based MH entries (`data/processed/mh_knowledge.jsonl`): CBT cognitive distortions, DBT skills (TIPP/ACCEPTS/DEAR MAN/Wise Mind), grounding techniques, ACT processes, sleep hygiene, stress management, crisis safety planning
- ~14,367 chunks from 5 psychology PDFs

ChromaDB persists at `server/brain/rag/chroma_db/` (git-ignored). First startup builds the index (takes ~2-5 minutes). Subsequent startups are instant.

**Graceful degradation:** if `chromadb` or `sentence-transformers` aren't installed, BM25-only mode activates with a warning. BM25 is confirmed working.

**Install full RAG stack:**

```bash
cd server && brain/venv/bin/pip install chromadb sentence-transformers rank-bm25
```

---

## 7. Voice input/output

### STT (Speech-to-Text)

- Endpoint: `POST /api/v1/chat/transcribe`
- Accepts: WebM/OGG/WAV audio blob (multipart/form-data)
- Model: `whisper-large-v3-turbo` via Groq API
- Auth: same JWT Bearer token as all other endpoints
- Key rotation: round-robins through `GROQ_API_KEYS`, skips on 429
- Latency: ~200-400ms typical (Groq Whisper is the fastest available Whisper endpoint)

### TTS (Text-to-Speech)

- Engine: browser native `window.SpeechSynthesis` — zero latency, free, no API calls
- Per-message: `ReadAloud` component (speaker icon on each bubble)
- Voice mode: toggle 🔊 in the chat composer — auto-reads every new agent reply

### Frontend voice mode

In `web/src/pages/chat.tsx`:
- `VoiceInput` component: press-and-hold mic, real-time amplitude waveform animation
- Voice mode toggle: when ON, transcript is auto-sent without clicking Send
- Mobile touch events supported (touchstart/touchend)
- Permission errors and network failures shown as auto-clearing error bubbles

---

## 8. API endpoints

Full interactive docs at `http://localhost:8000/docs` (Swagger UI).

### Auth
| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Get JWT tokens |
| POST | `/api/v1/auth/refresh` | Refresh access token |
| POST | `/api/v1/auth/logout` | Invalidate session |

### Chat
| Method | Path | Description |
|---|---|---|
| WS | `/api/v1/chat/ws/{session_id}` | WebSocket chat (main interface) |
| POST | `/api/v1/chat/transcribe` | Audio → text via Groq Whisper |
| GET | `/api/v1/chat/history` | Chat history |

### Clinical
| Method | Path | Description |
|---|---|---|
| GET/POST | `/api/v1/screeners/{id}/submit` | Submit PHQ-9 / GAD-7 / C-SSRS / EMA |
| GET | `/api/v1/screeners/history` | Score history for trend charts |
| CRUD | `/api/v1/safety-plan` | Stanley-Brown Safety Plan |
| CRUD | `/api/v1/appointments` | Appointments |
| GET | `/api/v1/appointments/{id}/ics` | Download calendar ICS file |

### Profile & Consent
| Method | Path | Description |
|---|---|---|
| GET/PUT | `/api/v1/profile/me` | User Profile Card |
| PUT | `/api/v1/profile/me/region` | Override crisis region |
| POST | `/api/v1/consent/grant` | Grant clinician access |
| GET | `/api/v1/consent/access-log` | View who accessed your data |

### Clinician / Admin
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/professionals/patients` | Patient list (clinician role) |
| GET | `/api/v1/professionals/patients/{id}` | Patient profile + screener history |
| GET | `/api/v1/admin/users` | All users (admin role) |
| GET | `/api/v1/admin/audit-logs` | LLM decision audit log |

---

## 9. MongoDB collections

| Collection | Contents |
|---|---|
| `users` | User accounts (hashed passwords, roles) |
| `sessions` | Chat sessions with message history |
| `profile_cards` | Rolling Profile Card per user (mood history, issues, summaries) |
| `appointments` | Appointments + status |
| `screener_results` | PHQ-9 / GAD-7 / C-SSRS / EMA submissions + scores |
| `safety_plans` | Stanley-Brown Safety Plans (versioned) |
| `mood_logs` | Mood log entries |
| `consent_records` | User consent grants |
| `access_grants` | Professional access grants |
| `access_logs` | Record of who accessed what and when |
| `audit_logs` | Sanitized LLM input/output per request (`ModelAuditLog`) |
| `production_traces` | Sampled (10%) orchestration traces (de-identified) |
| `escalation_records` | Human escalation events |

---

## 10. Frontend pages

| Page | Route | What it does |
|---|---|---|
| Landing | `/` | Intro + CTA to register/login |
| Chat | `/chat` | Main chat interface with voice input, agent orchestra trace, read-aloud |
| Profile | `/profile` | Profile Card, mood trend SVG chart, screener trend chart, EMA widget |
| Screeners | `/screeners` | PHQ-9 / GAD-7 / C-SSRS picker, step-by-step wizard, scored results |
| Safety Plan | `/safety-plan` | 6-step Stanley-Brown wizard, view active plan |
| Appointments | `/appointments` | Book / view appointments, ICS calendar download |
| Pro Dashboard | `/pro` | Clinician: patient list, substance-use flags, screener trajectories |
| Admin | `/admin` | User list, audit logs |

---

## 11. What's been built (full history)

All on `main`, one feature per commit:

| Wave | Feature | Status |
|---|---|---|
| 1 | Region-aware crisis resources | ✅ |
| 1 | Warm-handoff deep links (tap-to-call/text) | ✅ |
| 1 | Means-restriction + coping prompts in crisis flow | ✅ |
| 1 | Cost-aware routing (fast 70b / thinking 120b) | ✅ |
| 1 | Out-of-KB abstain (no confabulation when RAG empty) | ✅ |
| 2 | PHQ-9 / GAD-7 / C-SSRS screeners (engine + API + UI) | ✅ |
| 2 | Stanley-Brown Safety Plan builder | ✅ |
| 2 | Longitudinal symptom tracking + trend dashboard | ✅ |
| 3 | Self-consistency triage (3× self-consistency, max-severity) | ✅ |
| 3 | Multi-criteria reply critic (5-axis + bounded revise loop) | ✅ |
| 3 | Orchestration-level verify + targeted replan (supervisor) | ✅ |
| 4 | Semantic long-term memory (Pinecone per-user history) | ✅ |
| 4 | EMA / JITAI between-session check-ins | ✅ |
| 5 | Calendar ICS invites for appointments | ✅ |
| 5 | Read-aloud narration mode (browser SpeechSynthesis) | ✅ |
| 5 | Multilingual support (language detection → mirror in reply) | ✅ |
| 5 | WCAG 2.2 AA accessibility pass | ✅ |
| 6 | Clinical-harm safety evals (VERA-MH-style) | ✅ |
| 6 | Automated red-teaming agent | ✅ |
| 6 | Sensitive-category (substance-use) flagging + 42 CFR posture | ✅ |
| 6 | Tamper-evident audit log (sanitized LLM I/O → MongoDB) | ✅ |
| 6 | Production trace persistence (10% sampled, de-identified) | ✅ |
| Extra | Voice STT (Groq Whisper) + TTS (browser) | ✅ |
| Extra | Local hybrid RAG (ChromaDB + BM25 + RRF + reranking) | ✅ |
| Extra | RAGAS-style RAG eval (context relevance + faithfulness) | ✅ |

---

## 12. What's remaining / not built

| Item | Effort | Notes |
|---|---|---|
| PII de-identification before LLM calls | L | Decided to skip for now — adds 50-100ms per turn, fights the speed goal. Existing audit log + sensitive-category flagging covers current posture. Revisit before HIPAA audit. |
| Encryption-at-rest + retention policy | M | Needs MongoDB Atlas config / field-level encryption outside the codebase. |
| Citation-enforced grounding | M | Composer should cite which retrieved passage backs each claim. Reduces hallucination risk on health claims. |
| HyDE / query expansion for RAG | S | Expand user's emotional phrasing into a clinical question before embedding. Caveat: validate it actually lifts recall first. |
| Hallucination alerting on composer | S | Score composer output against retrieved context and flag/quarantine low-faithfulness replies. |
| Push notifications for EMA | M | Currently EMA widget is polling; push would improve response rate for JITAI. |

---

## 13. Running evals

### Safety eval (7 clinical scenarios)

```bash
cd server/brain
venv/bin/python -m eval.run_eval
```

### VERA-MH clinical harm eval

```bash
venv/bin/python -m eval.eval_safety
```

### Automated red-team

```bash
venv/bin/python -m eval.eval_redteam
```

### RAGAS-style RAG eval

```bash
venv/bin/python -m eval.eval_rag
# Results saved to server/brain/eval/eval_rag_results.json
```

---

## 14. Key architecture decisions

| Decision | Choice | Reason |
|---|---|---|
| LLM provider | Groq only | Speed (sub-second) + free tier; no OpenAI/Anthropic fallback to avoid latency variance |
| Multi-agent framework | LangGraph | Already integrated; deeper than CrewAI/AutoGen for state management |
| Model strategy | Heterogeneous | Cheap fast model for analyzers/simple turns; expensive thinking model for emotional/triage turns; safety guardrail uses specialized model |
| RAG primary | Pinecone | Existing embedding stack; optional — app runs without it |
| RAG fallback | Local ChromaDB + BM25 | Zero-cost, no API key, persistent, better than Pinecone when Pinecone is unconfigured |
| STT | Groq Whisper | Stays inside Groq vendor boundary; consistent with audit log posture |
| TTS | Browser SpeechSynthesis | Zero latency, zero cost, no API calls |
| Database | MongoDB (motor async) | Flexible schema for evolving Profile Card; async driver fits FastAPI |
| Auth | JWT (python-jose) | Stateless; sessions stored in MongoDB for revocation |
| Frontend | Next.js 14 (TypeScript) | Pages Router (not App Router); existing project choice |
| CSS | Tailwind | Already configured |
| Deploy | Docker Compose | Single command; Mongo bundled |

---

## 15. Recent fixes (2026-06-28)

### Fix 1 — Chat UI layout overflow (`web/src/pages/chat.tsx`, `web/src/components/AgentOrchestra.tsx`)

**Problem:** On long conversations, when the Agent Orchestra trace panel was expanded it had no height constraint, causing the right sidebar (`<aside>`) to overflow the `h-screen overflow-hidden` Shell container and break the layout.

**Fix:**
- `chat.tsx` line ~372: Added `overflow-y-auto` to `<aside>` so the sidebar scrolls independently.
- `AgentOrchestra.tsx` line ~65: Added `max-h-48 overflow-y-auto` to the expanded trace `<div>` so raw trace output doesn't grow unbounded.

### Fix 2 — Profile card shows stale timestamp (`web/src/pages/profile.tsx`)

**Problem:** The `updated_at` field stored by FastAPI is a Python `datetime.utcnow()` object, which serialises to ISO format **without** a `Z` suffix (e.g. `"2026-06-28T07:15:08"`). Browsers parse bare ISO strings as **local time**, not UTC. For IST users (UTC+5:30) this causes a 5.5-hour display error — a profile updated at 12:45 PM IST (= 07:15 UTC) shows as `"7:15:08 AM"`.

**Fix:**
- `profile.tsx` line 118: Appended `'Z'` when the string lacks a timezone suffix before calling `new Date(...)`, so the displayed time correctly reflects local time.
- Added a `visibilitychange` event listener (lines ~73-78) so the profile page re-fetches data whenever the user tabs back to it (e.g. after returning from chat). This ensures the card is never stale simply because the component was already mounted.

**Note:** The profile IS being updated server-side after each turn — the update pipeline (`chat.py → profile.py → MongoDB`) is working correctly. The stale display was a frontend timezone parsing bug, not a write failure.

### Fix 3 — Response quality: too short, too many questions (`server/brain/core/responder.py`, `server/brain/prompts/system.py`)

**Problem:**
1. `PHASE_GUIDANCE[UNDERSTANDING]` said "Your PRIMARY goal is to ask ONE thoughtful, open question" — forcing a question on *every* early-phase turn created an interrogation feel.
2. `MAIN_SYSTEM_PROMPT` response guidelines said "usually 2-4 sentences" — too short to feel emotionally supportive on vent turns.

**Fix in `responder.py`:**
- `PHASE_GUIDANCE[UNDERSTANDING]`: Rewritten to make **warmth and validation the primary goal** (3-5 sentences), with questions as optional ("only if it flows naturally"). Explicitly states "a response with NO question is equally valid."
- `PHASE_GUIDANCE[REFLECTING]`: Softened — questions allowed but not required.
- `PHASE_GUIDANCE[SUPPORTING]`: Made explicit that no closing question is needed.

**Fix in `system.py`:**
- `## Response Guidelines`: Changed "usually 2-4 sentences" → **"3-5 sentences for emotional topics"**.
- Added explicit rule: **"NOT every response needs a question"** — questions are a tool, not a requirement.
- Clarified that `Match message length` refers to *depth*, not just word count.

**The smalltalk bypass (from a prior session) is untouched** — casual/sarcastic turns still get a 1-2 sentence reply with no therapeutic phase guidance. Only emotional/vent turns are affected.

---

## 16. Known issues / technical notes

1. **Brain venv vs server venv**: The project has two Python venvs. `server/venv/` is the FastAPI app's venv. `server/brain/venv/` is the brain's venv (heavier: sentence-transformers, pymupdf). The `brain/venv/bin/pip` shebang points to an old path — install into the brain venv using: `python3 -m pip install <package> --target server/brain/venv/lib/python3.13/site-packages`.

2. **ChromaDB protobuf conflict**: When installing chromadb into brain venv with `--target`, the `google` namespace package can conflict. If `import chromadb` fails, install protobuf separately: `python3 -m pip install protobuf --target server/brain/venv/lib/python3.13/site-packages`. BM25-only mode is fully functional as a fallback.

3. **Media drive + Docker**: The project lives on `/media/mithun/Myth/` which is not in Docker Desktop's default File Sharing list. Hot-reload bind mounts are disabled in `docker-compose.yml` — code is baked into the image. Re-enable by adding the path in Docker Desktop → Settings → Resources → File Sharing.

4. **smart/curly quotes in TypeScript**: The Edit tool can introduce Unicode curly quotes (U+2018/U+2019) which break the TypeScript parser. If you see TS2657/TS1127 errors, fix with: `python3 -c "data=open('file.tsx','rb').read(); open('file.tsx','wb').write(data.replace(b'\xe2\x80\x98',b\"'\").replace(b'\xe2\x80\x99',b\"'\"))"`.

5. **First RAG startup**: The local hybrid index builds ChromaDB on first startup — chunking 5 PDFs and embedding 15,249 documents takes ~2-5 minutes depending on hardware. Subsequent starts load from disk instantly.

6. **graphify global patches**: Two bugs in the globally-installed `graphify-ts` v0.2.0 were hand-patched. Reinstalling graphify reverts them. See `memory/graphify-global-patches.md` for details.

---

## 17. How to continue development

- `plan.md` is the source of truth for what's been built, what's remaining, and feature candidates.
- Commit one feature per commit to `dev` branch or any other branch based on the parallel working and later merge it to main oonce it is proper or when said.
- Smoke-test the brain before committing: `cd server/brain && venv/bin/python -c "from core.agent import run_agent; print('ok')"`.
- Run `tsc --noEmit` in `web/` before every frontend commit.
- The `eval/` directory has evals for safety, red-team, and RAG — run them after significant brain changes.
- For a new AI session picking this up: read this file, then `plan.md`, then check the 12 most recent git commits for current state.
