# Psychology Agent — Rebuild & Hardening Plan

> **Status:** Phase 0 ✅ · Phase 1 (multi-agent brain, Groq-only) ✅ · Phase 2 (roles/profile/consent/handoff) ✅ · Phase 3 (clean clinical UI, all roles) ✅ · Phase 4 (appointments, journal, eval harness, metrics, data-deletion, CI) ✅. **All phases complete** — see `TESTING.md` for the test plan.
> **Owner:** Myth (Project Lead / AI) · **Last updated:** 2026-06-18
> **This file is the source of truth.** Update the checkboxes and "Decisions Log" as work progresses so future sessions keep context.

---

## 0. What this project is

A **RAG-based, multi-agent mental-health triage companion** — the *first level before a real psychologist*.

- A person who can't reach a psychologist (night, no appointment, cost, stigma) can chat here.
- Multiple specialist **agents analyze each message in parallel** — what the user *really* means: mood, sarcasm/tone, clinical issue type, physical-health/fitness signals, intent — and a **reasoning ("thinking") model** synthesizes an empathetic reply grounded in RAG.
- If the conversation turns **extreme/suicidal**, it **escalates to a real psychologist** (human handoff), and always surfaces crisis resources.
- Every user has a **Profile Card** (rolling summary of what they're going through, mood/risk trend, issue categories). **Only the user can share it** with a psychologist.
- **Multi-role login:** normal user · psychologist · admin.
- This is a **major engineering course project** — it must be correct, robust, and demoable, with a **clean, clinical UI**.

---

## 1. Decisions Log (locked in 2026-06-15)

| # | Decision | Choice |
|---|----------|--------|
| D1 | Service topology | **Merge the standalone `agent/` service into the `backend/`** — the multi-agent brain becomes an in-process package the FastAPI backend calls. Fixes the broken bridge; auth/DB always enforced. |
| D2 | Specialist agents | Build **all four** chosen (Safety/Crisis+Mood, Sarcasm/Tone, Clinical classifier, Health+Fitness) **plus** the additional agents researched in §5. |
| D3 | Run/deploy | **Slim docker-compose**: `backend (+agent)`, `frontend`, `mongo`. Drop Redis + the separate agent container. |
| D4 | Phasing | **Recommended order:** Stabilize/clean → Multi-agent brain → Profile card + roles/handoff → Clean UI. |
| D5 | LLM strategy | **Groq ONLY** (revised 2026-06-18): **multi-key round-robin (up to ~10 keys) + per-key 429 cool-down/`retry-after` failover**. **Gemini fallback and Ollama fully removed** — no third-party provider. Heterogeneous *thinking* models per reasoning role so agents deliberate with diversity: analyzers `llama-3.1-8b-instant`, guardrail `openai/gpt-oss-safeguard-20b`, triage `openai/gpt-oss-20b`, composer `openai/gpt-oss-120b`, critic `qwen/qwen3-32b`, general/responder `llama-3.3-70b-versatile`. All swappable via `.env`. |
| D6 | Orchestration framework | **Keep & deepen LangGraph** (revised 2026-06-18). Considered CrewAI/AutoGen but chose LangGraph: it is already a real multi-agent framework, keeps deterministic crisis safety, and preserves the custom Groq key-pool + per-request orchestration trace. |

> ⚠️ These can change — if you revisit a decision, edit the row and note why.

---

## 2. Current State — Honest Assessment

### What exists and works
- **Backend** (FastAPI + MongoDB + JWT + WebSocket): auth (register/login/anonymous), sessions, messages, user profile read/update, WS chat loop, AI bridge. Reasonable structure.
- **Agent** (LangGraph, separate FastAPI on :8001): linear pipeline `analyze_mood → detect_crisis → check_escalation → generate_response`, with mood/crisis tools, psychology system prompts, response templates, and a Pinecone RAG retriever.
- **RAG:** PDF + counseling-JSONL ingestion into Pinecone, local `all-MiniLM-L6-v2` embeddings (384-dim).
- **Frontend:** a single, working dark-themed chat page (Next.js + Tailwind).
- **Secrets hygiene (partial):** `.env` is **not** tracked and **never** entered git history. Good.

### The core gap vs. the vision
- **There is no multi-agent system.** It's a single linear graph. No sarcasm/clinical/health/intent analysis, no agent-to-agent communication, no reasoning model.
- **No Profile Card, no roles beyond an `is_professional` boolean, no human handoff, no consent/sharing, no admin.**
- **UI** is a single chat screen with a dark gradient — not the clean clinical product described, and no login/role/profile/dashboard pages.

---

## 3. Findings — Bugs, Security, Dead Code (fix these)

### 🔴 Security
| ID | Issue | Where | Fix |
|----|-------|-------|-----|
| S1 | **JWT signed with insecure default.** `config.py` reads `SECRET_KEY` but `.env` defines `JWT_SECRET` → the env value is ignored and the hardcoded `"your-secret-key-change-this-in-production"` is used. Anyone can forge tokens. | `backend/app/config.py:29`, `.env:41` | Read `JWT_SECRET` from env, no usable default, fail-fast in prod. |
| S2 | **Live API keys sit in local `.env`** (Groq, Gemini, Pinecone) and were shared during planning. Not in git, but treat as exposed. | `.env` | **Rotate all three keys.** Keep only in `.env`; ship `.env.example` with placeholders. |
| S3 | **Agent is unauthenticated and public**, and the **frontend calls it directly** (`localhost:8001/chat`), bypassing all backend auth/DB. | `agent/main.py`, `frontend/src/pages/index.tsx:54` | Resolved by **D1 merge** — chat goes frontend → backend (authed) → agent brain in-process. |
| S4 | **CORS `allow_origins=["*"]` with `allow_credentials=True`** on the agent (invalid + permissive). | `agent/main.py:79` | Lock to known origins; backend already does this correctly. |
| S5 | No rate limiting, no abuse/jailbreak guardrails, no medical-advice disclaimer (this is a health product → liability). | global | Add guardrail agent (§5), disclaimer, basic rate limiting, input caps. |

### 🟠 Bugs / Integration
| ID | Issue | Where | Fix |
|----|-------|-------|-----|
| B1 | **Backend→agent bridge is broken**: posts to `{AGENT_URL}/api/chat`, agent only serves `/chat` → guaranteed 404, always hits the error fallback. | `backend/app/services/ai_bridge.py:44` | Moot after merge; otherwise fix path + response shape. |
| B2 | **RAG metadata mismatch**: PDF chunks store `{text,...}` but the retriever formats `metadata["question"]`/`["response"]` → PDF hits render blank in the prompt. | `rag/pdf_ingestion.py` vs `rag/retriever.py` | Normalize one chunk schema; have the retriever handle both `text` and `question/response`. |
| B3 | **RAG retrieval blocks the event loop**: synchronous embedding + Pinecone query inside the async response node. First call also lazy-loads the embedding model (slow). | `agent/core/agent.py:238`, `rag/embeddings.py` | Run RAG in a threadpool / async; preload the embedding model at startup. |
| B4 | **Agent response has no `metadata`**, but the WS handler reads `agent_response.get("metadata")` → always `None`; mood/crisis never persisted to messages. | `backend/app/api/v1/chat.py:228` | Return structured analysis from the brain and persist it. |
| B5 | **Sessions are in-memory** in the agent (`sessions = {}`) → lost on restart, can't scale. | `agent/main.py:32` | Use MongoDB (already modeled) as the single store after merge. |
| B6 | **`.env` not loaded in native run**: `start_project.sh` `cd`s into subdirs, but `pydantic-settings` reads `.env` relative to CWD (root). Keys silently missing locally. Also `DATABASE_URL` is set for native (`localhost`) but Docker needs `mongo`. | `start_project.sh`, both `config.py` | One unified settings + explicit env path; document Docker vs native URLs. |

### 🟡 Dead code / Duplication / Clutter (verified imported nowhere)
| ID | Item | Action |
|----|------|--------|
| C1 | `agent/core/state.py` — second `AgentState` definition, **unused**. | Delete; keep one state in the brain. |
| C2 | `agent/memory/conversation.py` — Redis/in-memory store, **unused**. | Delete (Mongo is the store) or repurpose only if needed. |
| C3 | `agent/tools/escalation.py` — richer escalation logic, **never imported**; graph uses a trivial inline check. | Fold its logic into the new Triage agent, then delete. |
| C4 | `MoodType` / `CrisisLevel` enums **duplicated** across `agent.py`, `state.py`, `crisis.py`, `mood.py`, `escalation.py`, `system.py`. | One shared `enums.py`; import everywhere. |
| C5 | **12 `.pyc` files are tracked** in git despite `.gitignore`. | `git rm -r --cached **/__pycache__`; confirm ignore. |
| C6 | `shared/` is empty; `docs/PROJECT_DOCS.md` references files that don't exist (chat.tsx, ChatBubble, etc.); `myth-agent.md` still says "Cycology". | Remove/rewrite docs to match reality. |
| C7 | Local `agent/venv` + `backend/venv` clutter the working tree (not tracked). | Leave a single documented venv strategy; ignore both. |

---

## 4. Target Architecture (after merge)

```
                ┌────────────────────────────────────────────────────┐
   Browser ───► │ FRONTEND (Next.js, clean clinical UI, role-aware)   │
                └───────────────┬────────────────────────────────────┘
                       REST + WebSocket (JWT)
                                │
                ┌───────────────▼────────────────────────────────────┐
                │ BACKEND (FastAPI) — single service                  │
                │  API: auth · chat · profile · professionals · admin │
                │  RBAC + sessions + persistence (MongoDB)            │
                │                                                     │
                │   ┌──── Agent Brain (LangGraph, in-process) ─────┐  │
                │   │ 1. load history + profile context            │  │
                │   │ 2. PARALLEL analyzers ─► structured signals  │  │
                │   │      crisis · mood · sarcasm · clinical ·    │  │
                │   │      health/fitness · intent+summary         │  │
                │   │ 3. aggregate → 4. triage/escalation decision │  │
                │   │ 5. guardrail/scope check                     │  │
                │   │ 6. RAG retrieve (async)                      │  │
                │   │ 7. responder (THINKING model) → reply        │  │
                │   │ 8. (optional) reply critic                   │  │
                │   │ 9. profile updater → persist signals/summary │  │
                │   └──────────────────────────────────────────────┘  │
                │   LLM layer: GroqKeyPool(round-robin+429 failover)  │
                │              Groq ONLY — no third-party fallback    │
                └───────┬───────────────────────────┬────────────────┘
                        │                           │
                 ┌──────▼──────┐            ┌────────▼────────┐
                 │  MongoDB    │            │ Pinecone (RAG)  │
                 │ users/...   │            │ (or local FAISS)│
                 └─────────────┘            └─────────────────┘
```

**Human handoff:** when triage = *immediate*, mark the session escalated, push it to a professional queue, notify available psychologists (WS / dashboard), and let a professional **take over** the live session (bot steps back). Crisis resources are shown immediately regardless.

---

## 5. The Multi-Agent Brain (the heart)

You picked all four analyzers and asked me to research what else helps. Final recommended roster:

### Analyzer agents (run in parallel — fan-out)
| Agent | Status | Output (structured JSON) | Why |
|-------|--------|--------------------------|-----|
| **Safety / Crisis** | chosen · essential | `risk_level`, `signals`, `requires_human` | Detects suicide/self-harm/imminent danger. Drives human handoff. Keep an LLM call **and** a keyword fast-path as a safety net. |
| **Mood / Sentiment** | chosen | `mood`, `valence(-1..1)`, `intensity` | Emotional state; feeds tone + profile trend. |
| **Sarcasm / Tone** | chosen | `is_sarcastic`, `tone`, `literal_vs_intended` | So the bot reads real meaning, not literal words. |
| **Clinical Issue Classifier** | chosen | `categories[]` (anxiety, depression, trauma, stress, relationship, grief, …), `confidence` | Maps the issue type; powers the Profile Card. *Triage label only — never a diagnosis.* |
| **Health & Fitness / Lifestyle** | chosen | `physical_signals`, `sleep`, `activity`, `substances` | Physical factors that affect mental state. |
| **Intent & Summary** | **added** | `intent` (vent / advice / info / crisis / smalltalk), `turn_summary`, `key_facts[]` | Routes the conversation and continuously updates the rolling profile summary. |

### Control / decision agents
| Agent | Status | Role |
|-------|--------|------|
| **Triage / Escalation Decision** | **added** | Fuses all signals → action: `continue` · `offer_resources` · `suggest_professional` · `immediate_human_handoff`. Replaces the brittle keyword-only check (absorbs `escalation.py` logic). |
| **Guardrail / Scope & Moderation** | **added** | Keeps the bot in scope (support, not diagnosis/medication), blocks jailbreaks/harmful requests, enforces the disclaimer. Runs on input and optionally on the drafted reply. |

### Generation & persistence
| Agent | Status | Role |
|-------|--------|------|
| **Response Composer (THINKING model)** | core | The main responder. Synthesizes signals + RAG + history into an empathetic, phase-appropriate reply using a Groq reasoning model. |
| **Reply Critic** | optional | Lightweight self-check (safety/empathy/scope) before sending. Adds latency/cost — enable for the demo, flag-gate otherwise. |
| **Profile Summarizer / Updater** | **added** | Writes signals + updated rolling summary, risk trend, and issue categories to the user's Profile Card. |

### ⚙️ Performance note (important for a "best working" build)
Running 6 analyzers as 6 LLM calls per message is slow and burns rate limits. Mitigations:
- **Collapse the non-safety analyzers into ONE structured LLM call** that returns all of mood/sarcasm/clinical/health/intent as a single JSON object.
- **Keep Safety/Crisis as its own dedicated call** (reliability) **+ keyword fast-path** (instant, zero-cost short-circuit).
- Run the two calls **concurrently** (`asyncio.gather`).
- Use a **fast small model** (e.g. `llama-3.1-8b-instant`) for analysis, a **reasoning model** for the composer.
- Enforce JSON via structured output / function calling + Pydantic validation.

### Groq multi-key round-robin (`GroqKeyPool`)
- `GROQ_API_KEYS` = comma-separated keys in `.env`.
- Round-robin per request; on `429`/rate-limit mark that key cooling-down (honour `retry-after`) and try the next; when **all** keys cool → raise a clear error (no third-party fallback).
- **Chosen models** (verified available on Groq, 2026-06-18): analyzers `llama-3.1-8b-instant`, guardrail `openai/gpt-oss-safeguard-20b`, triage `openai/gpt-oss-20b`, composer `openai/gpt-oss-120b`, critic `qwen/qwen3-32b`, general responder `llama-3.3-70b-versatile`. (`deepseek-r1-distill-llama-70b` was decommissioned by Groq → replaced.) All behind config for one-line swaps.

---

## 6. Profile Card, Roles & Human Handoff

### Roles & RBAC
- Roles: `user` (default) · `professional` · `admin`.
- **Professionals are admin-verified** (`is_verified`) — never let anyone self-claim a clinician on a health product.
- Add an RBAC dependency (`require_role(...)`); role-aware login + dashboards.

### Profile Card (`profiles` collection, keyed by user)
- `rolling_summary`, `current_risk`, `mood_trend[]`, `issue_categories[]`, `key_facts[]`, `updated_at`, history snapshots.
- Maintained by the **Profile Updater** agent.
- **Consent-gated sharing** (`consents` collection): default **private**; the **user** grants a specific professional access *or* generates a **time-limited share token**. Admin oversight is available per your request — **note the privacy caveat** and log all profile access.
- Professional dashboard: shared + escalated clients → view card (and transcript only with consent).

### Escalation / handoff
- `escalations` queue; notify available professionals (WS/badge); professional **takes over** the live session; bot steps back; crisis resources always shown.

---

## 7. Folder Structure (ACTUAL, after the 2026-06-19 restructure)

The brain was moved from a top-level `agent/` service into `server/brain/` (it
always ran in-process), `frontend/` → `web/`, `backend/` → `server/`, the two
requirements files merged into one, and dead scaffolding was deleted (`shared/`,
`docs/`, `.agent/`, `start_project.sh`, the standalone agent server + its Dockerfile,
`docker-working.txt`, `tunnel.log`).

```
psychology-agent/
├── server/                          # ONE Python service (API + brain)
│   ├── app/                         # FastAPI web service
│   │   ├── main.py  config.py
│   │   ├── api/v1/                  # auth, chat, users, profile, consent, professionals, admin, appointments
│   │   ├── api/deps.py              # RBAC (require_role / require_admin / require_verified_professional)
│   │   ├── models/  schemas/
│   │   ├── services/                # auth, chat, brain(bridge), profile, consent, escalation,
│   │   │                            #   professionals, admin, account, mood, appointments
│   │   └── utils/                   # database, websocket, security, ratelimit
│   ├── brain/                       # ← the multi-agent brain (sources root, on sys.path)
│   │   ├── core/                    # agent(LangGraph), analysis, triage, responder, critic,
│   │   │                            #   guardrails, llm(GroqKeyPool), trace, profile, enums, config
│   │   ├── prompts/  tools/  rag/   # prompts · crisis/mood tools · embeddings/ingestion/retriever
│   │   ├── eval/                    # safety/quality harness (scenarios + runner)
│   │   └── data/                    # PDFs + datasets (gitignored)
│   ├── requirements.txt             # one merged file (API + brain)
│   └── Dockerfile
├── web/                             # Next.js — clean clinical, multi-page, role-aware
│   └── src/{pages,components,lib,styles}
├── docker-compose.yml               # server · web · mongo
├── .env.example  README.md  plan.md  TESTING.md  CONTRIBUTING.md
└── .github/workflows/ci.yml
```

> **D7 (2026-06-19):** merge `agent/` → `server/brain/`, rename `frontend/` → `web/`
> and `backend/` → `server/`, one requirements file, remove the standalone agent
> server (brain is library-only, imported in-process) and all dead scaffolding.

---

## 8. Clean Clinical UI (Phase 3)

- **Look:** light, calm, trustworthy (soft blue/green/neutral), strong typography, generous spacing — a healthcare product, not the current dark gradient. Accessible (WCAG AA), mobile-responsive.
- **Consider** a component kit (e.g., shadcn/ui) for fast, consistent polish.
- **Pages:** landing · login/register (role-aware, anonymous option) · chat (subtle mood/phase chips, crisis banner, disclaimer) · profile card (user view + share controls) · professional dashboard · admin dashboard.
- **Wiring:** all via the backend (REST + WS) — never the agent directly.

---

## 9. Phased Roadmap (recommended order — D4)

### Phase 0 — Stabilize & Clean (foundation)
- [x] Fix `JWT_SECRET` loading + fail-fast in prod (S1) — backend reads `JWT_SECRET` now; strong 64-char dev secret set in local `.env`. *(done 2026-06-15)*
- [ ] Rotate Groq/Gemini/Pinecone keys (S2) — **USER ACTION**: keys were exposed during review; rotate them on the provider consoles, then update `.env`.
- [x] `git rm --cached` the 12 tracked `.pyc`; ignores confirmed (C5). *(done)*
- [x] Delete dead code: `core/state.py`, `memory/conversation.py`, `tools/escalation.py` (C1–C3). *(done)*
- [ ] Dedup enums into `enums.py` (C4) — deferred to the merge to avoid double rework.
- [~] All `Settings` now load the repo-root `.env` by absolute path (partial B6, fixes native key-loading); full single-`config.py` unification deferred to the merge. Added `.env.example`. *(partial done)*
- [x] Fix RAG: dual-schema retriever (B2), off-thread retrieval + startup embedding preload (B3). *(done 2026-06-15)*
- [~] **Merge agent into backend**: brain runs in-process behind auth+DB (`app/services/brain.py`), REST `/api/v1/chat/message` + WS persist messages & analysis to MongoDB and set session crisis/escalation flags; HTTP `ai_bridge` removed (B1,B4,B5). Frontend now chats via the backend (anonymous auth + REST, `frontend/src/lib/api.ts`), resolving S3. Also fixed a passlib/bcrypt5 auth bug. Docker/requirements now unified (slim compose + merged image). **Physical file relocation (into `app/agent/`) still pending (optional cleanup).** *(backend + frontend wired & E2E-tested 2026-06-15)*
- [x] Slim docker-compose (backend+frontend+mongo; brain merged into the backend image), unified deps (one image/venv installs both requirement sets), `.dockerignore`, rewritten `start_project.sh`. Backend CORS already restricts origins (S4); standalone agent CORS is dev-only now. *(done 2026-06-15)*
- [ ] Smoke tests + health checks; rewrite README/docs to match reality (C6).

> **Not committed** — all Phase 0 changes are staged/working-tree only, for your review. Commit when ready.

### Phase 1 — Multi-Agent Brain + Thinking Models  ✅ COMPLETE (2026-06-18)
- [x] LLM layer: Groq-ONLY `GroqKeyPool` (round-robin up to ~10 keys + per-key 429 cool-down honouring `retry-after` + bounded transient retries; clear error when all cool). **Gemini/Ollama removed.** `pool.stats()`/`index_of()`. `agent/core/llm.py`. *(rebuilt 2026-06-18)*
- [x] Analyzers as structured-output LLM calls: crisis (+keyword fast-path) + combined mood/sarcasm/clinical/health/intent+summary in one call; run concurrently. `core/analysis.py`, `core/enums.py`, router `astructured()`. *(done 2026-06-15)*
- [x] Orchestrator: concurrent analyzers + guardrail → aggregate → triage → RAG → responder (reasoning model) → **reply critic**. `core/agent.py`, `core/triage.py`, `core/responder.py`, `core/critic.py`. *(done 2026-06-18)*
- [x] **Deliberative triage**: deterministic safety floor (acute risk → `immediate_human`, no LLM) + reasoning-model deliberation clamped so it can only *raise* care. `core/triage.py` (`openai/gpt-oss-20b`). *(done 2026-06-18)*
- [x] **Reply Critic**: a second thinking model (`qwen/qwen3-32b`) reviews safety/empathy/scope and one-shot-revises the draft; crisis templates never critiqued; flag-gated `ENABLE_CRITIC`. `core/critic.py`. *(done 2026-06-18)*
- [x] **Orchestration trace**: per-request, async-safe record of every agent call (agent · model · key# · latency · note) + milestones, surfaced live on REST/WS + standalone `/chat`; `/health` reports key-pool stats. `core/trace.py`. *(done 2026-06-18)*
- [x] Robust crisis/escalation via signal fusion (not keyword-only); structured analysis (mood, sarcasm, intent, clinical, triage rationale/confidence, requires_human) surfaced in the chat API. *(done 2026-06-18)*
- [x] Guardrail/scope agent (`core/guardrails.py`, model `gpt-oss-safeguard-20b`): blocks self-harm-methods / harm-to-others / jailbreak / off-topic without muzzling genuine distress; robust JSON structured output (string-bool/enum coercion). *(done 2026-06-15)*
- [x] Medical-advice **disclaimer** (chat composer) + basic **rate limiting** (30 msgs/min/user on REST+WS, `app/utils/ratelimit.py`) — closes S5. *(done 2026-06-18)*

### Phase 2 — Profile Card + Roles + Human Handoff  ✅ COMPLETE (backend, 2026-06-18)
- [x] Roles + RBAC: `UserRole` (user/professional/admin) + `is_verified`; `require_role`/`require_admin`/`require_verified_professional`; admin-verified professionals (never self-claimable); admin API + `/admin/bootstrap` (X-Bootstrap-Secret) to seed the first admin. *(done 2026-06-18)*
- [x] `profiles` collection + **Profile Updater agent** (`agent/core/profile.py`): rolling summary + key facts via LLM, deterministic mood-trend/issue-categories/risk merge; upserted after every turn (REST + WS); user reads own card at `GET /profile/me`. *(done 2026-06-18)*
- [x] Consent model + share tokens; user-controlled grant/revoke; `has_consent` gate + `access_logs` (user sees who accessed via `/consent/access-logs`). *(done 2026-06-18)*
- [x] Professional dashboard (`/professionals/*`): consented + escalated clients; gated+logged Profile Card & transcript views; **escalation queue** (auto-created on `immediate_human`); **live takeover** via WS (claim → bot steps back, messages relay both ways → close); professional notification WS feed. *(done 2026-06-18)*
- [ ] Frontend for these (role-aware login, profile card UI, professional dashboard) → **Phase 3**.

### Phase 3 — Clean Clinical UI  ✅ COMPLETE (2026-06-18)
- [x] New design system: calm sage-tinted clinical palette, Bricolage Grotesque / Inter / IBM Plex Mono, shared primitives, role-aware `Shell`. `frontend/src/components`, `styles/globals.css`, `tailwind.config.js`. *(done)*
- [x] Multi-page, role-aware: landing · login/register (member/clinician + anonymous) · chat · profile card · clinician dashboard · admin. Full typed API client + `AuthProvider` guards. *(done)*
- [x] **Chat over WebSocket** with the signature **AgentOrchestra** trace visualiser (agents/models/keys/latency), mood/intent/risk chips, triage rationale, crisis banner (Tele-MANAS), disclaimer, and clinician-handoff banner. *(done)*
- [x] **Profile Card UI** (summary, mood-trend sparkline, themes, key facts) + consent/sharing (mint share code, revoke, access logs). *(done)*
- [x] **Clinician dashboard**: live escalation queue (WS), claim→take-over→hand-back, live transcript relay, gated client card view, redeem share code; pending-verification state. *(done)*
- [x] **Admin dashboard**: filter + verify/revoke clinicians. *(done)*
- [x] Responsive, visible keyboard focus, reduced-motion respected; `next build` passes (9 pages). *(done)*

### Phase 4 — Polish & Extras  ✅ CORE COMPLETE (2026-06-18)
- [x] **Appointments**: members book verified clinicians; clinicians confirm/decline (`appointments` model/service/API + member `/appointments` page + clinician Sessions tab). *(done)*
- [x] **Mood journal/tracker**: self-logged check-ins (`mood_logs`) on the Profile Card page. *(done)*
- [x] **Agent evaluation harness** (`agent/eval/`): 7 safety/quality scenarios with range-based invariants; online (LLM) + offline (keyword) modes; **7/7 passing**. *(done)*
- [x] **Observability**: admin **System metrics** (`GET /admin/metrics` — user/session/escalation/appointment counts + Groq key-pool stats) + the per-request orchestration trace. *(done)*
- [x] **Data-retention control**: `DELETE /users/me` wipes the account + all data ("right to be forgotten") with a profile Danger Zone. *(done)*
- [x] **CI**: GitHub Actions — frontend build + offline agent safety-net eval. *(done)*
- [x] **TESTING.md**: full per-phase manual test checklist. *(done)*
- [ ] Deferred (low demo value / infra): multilingual, voice/video, deployment automation (Vercel+Render), encryption-at-rest review (Mongo Atlas), LangSmith.

---

## 10. Open Questions (decide before/while building)
- **Vector DB:** stay on Pinecone, or switch RAG to local **FAISS/Chroma** to drop an external dependency for the demo? (Lower ops, fully free, offline.)
- **Anonymous users + Profile Card:** anonymous accounts have no recovery — how should their profile/consent work if they clear the session?
- **Professional verification:** what proof/flow does admin use to verify a clinician (for the course demo, a manual admin toggle is fine)?
- **Reasoning-model cost/latency budget:** is the slower thinking model acceptable for the composer, or reserve it for triage only?
- **Region for crisis resources:** auto-detect vs. user setting (currently hardcoded to India).

---

## 11. Quick Wins (safe to do anytime, low risk)
- Rotate the three API keys (do this first).
- Untrack `.pyc`; tidy `.gitignore`.
- Delete the three dead modules + dedup enums.
- Add `.env.example` with placeholders; remove secrets-shaped defaults from code.
- Fix the `JWT_SECRET` mismatch (one-line, closes a real auth hole).
