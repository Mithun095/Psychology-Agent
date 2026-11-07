# ARCHITECTURE — Psychology Agent ("Aria")

Deep documentation of the project: what it is, **why** it's built this way, **how**
it works, and **how the multi-agent orchestration happens**. For setup/running see
[`RUN.md`](RUN.md); for the test plan see [`TESTING.md`](TESTING.md); for a short
overview see [`README.md`](README.md).

## Contents

1. [Vision & motivation (the *why*)](#1-vision--motivation-the-why)
2. [System architecture (the *what*)](#2-system-architecture-the-what)
3. [Request lifecycle (a message, end to end)](#3-request-lifecycle-a-message-end-to-end)
4. [The multi-agent brain (the *heart*)](#4-the-multi-agent-brain-the-heart)
5. [The Groq LLM layer (round-robin key pool)](#5-the-groq-llm-layer-round-robin-key-pool)
6. [Orchestration trace (observability)](#6-orchestration-trace-observability)
7. [RAG (retrieval-augmented grounding)](#7-rag-retrieval-augmented-grounding)
8. [The backend service (API, auth, RBAC)](#8-the-backend-service-api-auth-rbac)
9. [Data model](#9-data-model)
10. [Profile Card & the Profile Updater agent](#10-profile-card--the-profile-updater-agent)
11. [Consent, privacy & data deletion](#11-consent-privacy--data-deletion)
12. [Human handoff (escalation & live takeover)](#12-human-handoff-escalation--live-takeover)
13. [Safety design](#13-safety-design)
14. [The frontend](#14-the-frontend)
15. [Key design decisions & trade-offs](#15-key-design-decisions--trade-offs)
16. [Limitations & future work](#16-limitations--future-work)

---

## 1. Vision & motivation (the *why*)

**The problem.** Reaching a psychologist is hard at the exact moments people need
support most — at night, without an appointment, without money, or past the stigma
of asking. Between "I'm struggling right now" and "I have a therapist on Tuesday"
there is a gap.

**The product.** Aria is a **first level of triage before a real psychologist**: a
calm, private place to be heard immediately, that *knows its limits* and brings a
human in when things turn serious. It is **support, not diagnosis or treatment.**

**The research thesis.** The core contribution is **agent orchestration**. Instead of
one LLM answering alone, a **crew of specialist "thinking" agents** — each a
*different* model with a narrow job — analyse a message in parallel and **deliberate**
to produce one empathetic, grounded, safety-checked reply. The system is built to make
that collaboration **visible** (every reply ships a trace of which agents/models ran).
Heterogeneous models are a deliberate choice: diverse reasoners cross-checking each
other beat one model talking to itself.

**Non-negotiables that shaped the design:**
- **Safety is deterministic.** Crisis detection and escalation must *never* depend on
  a model "deciding" to escalate. A rules-based safety floor guarantees it.
- **Privacy by default.** A user's conversations and profile are theirs; nothing is
  shared with a clinician without explicit, revocable consent, and every access is logged.
- **Honest scope.** The bot supports; it never diagnoses or prescribes. A guardrail
  agent and a disclaimer enforce this.

---

## 2. System architecture (the *what*)

Three layers. The brain runs **in-process inside the server** (not as a separate
service), so authentication and the database are always enforced and there is no
internal network hop to secure.

```
                 ┌─────────────────────────────────────────────────────────┐
   Browser ────► │ web/  — Next.js (role-aware, clean clinical UI)          │
                 └───────────────┬─────────────────────────────────────────┘
                         REST + WebSocket (JWT)
                                 │
                 ┌───────────────▼─────────────────────────────────────────┐
                 │ server/  — ONE FastAPI service                           │
                 │   app/    auth · RBAC · chat(REST+WS) · profile ·        │
                 │           consent · professionals · admin · appointments │
                 │                                                           │
                 │   ┌──── brain/ (LangGraph, in-process) ──────────────┐   │
                 │   │ analyze → triage → respond  (the multi-agent loop)│   │
                 │   │ Groq key-pool router · orchestration trace · RAG  │   │
                 │   └───────────────────────────────────────────────────┘  │
                 └───────┬───────────────────────────────┬─────────────────┘
                         │                                │
                  ┌──────▼──────┐                 ┌───────▼────────┐        ┌──────────┐
                  │  MongoDB    │                 │ Pinecone (RAG) │        │  Groq    │
                  │ (all state) │                 │  (optional)    │        │  (LLM)   │
                  └─────────────┘                 └────────────────┘        └──────────┘
```

- **`web/`** — Next.js (pages router) + TypeScript + Tailwind. Talks only to the
  server (REST + WebSocket), never to the brain directly.
- **`server/app/`** — FastAPI: JWT auth, role-based access control, REST + WebSocket
  chat, and all the domain services.
- **`server/brain/`** — the multi-agent brain: a LangGraph orchestration over a
  Groq-only LLM layer, imported in-process by `server/app/services/brain.py` (which
  adds `server/brain` to `sys.path`; the brain's top-level packages are `core/`,
  `tools/`, `prompts/`, `rag/`, `eval/`).
- **MongoDB** — every piece of state (users, sessions, messages, profiles, consents,
  escalations, appointments, …).
- **Pinecone** — optional vector store for RAG grounding (local 384-dim embeddings).
- **Groq** — the *only* LLM provider, accessed through a multi-key round-robin pool.

---

## 3. Request lifecycle (a message, end to end)

What happens when a user sends *"I've been overwhelmed at work and can't sleep"*:

1. **Web → server.** The chat page holds an authenticated **WebSocket**
   (`/api/v1/chat/ws/{session_id}?ticket=T`, a 60s single-use ticket from `POST /api/v1/auth/ws-ticket`). The user message is sent over it (REST
   `POST /api/v1/chat/message` is the equivalent one-shot path).
2. **Persist + guard.** The server saves the user message, checks the per-user rate
   limit, and — if a clinician has taken the session over — relays to them and stops
   (the bot steps back). Otherwise it calls the brain.
3. **Brain runs** (`run_agent`) — see §4:
   - **analyze** node: the safety, signals, and guardrail agents run **concurrently**.
   - **triage** node: a deterministic safety floor + a reasoning agent decide the level
     of care.
   - **respond** node: the composer writes a RAG-grounded reply; the critic reviews and
     may revise it. Acute crisis short-circuits to a deterministic template.
4. **Persist + flags.** The reply is saved with lean analysis metadata; the session is
   flagged if crisis/escalation; if escalation is needed, an item is queued and
   connected clinicians are notified live.
5. **Profile update.** The Profile Updater agent folds the exchange into the user's
   rolling Profile Card (best-effort, never blocks the reply).
6. **Server → web.** The reply is pushed back over the WebSocket together with the
   **orchestration trace** (which agents/models/keys ran, with latencies), the mood/
   intent/risk signals, and the triage rationale — which the UI renders live.

Typical end-to-end latency is a few seconds; the composer (a large reasoning model)
dominates it.

---

## 4. The multi-agent brain (the *heart*)

Code: `server/brain/core/`. The orchestrator is a **LangGraph** `StateGraph` with three
nodes — **analyze → triage → respond** (`agent.py`).

```
  user message
       │
       ▼
┌───────────────── analyze (parallel fan-out, asyncio.gather) ─────────────────┐
│   Safety/Crisis        Signals (mood·sarcasm·clinical·health·intent)   Guardrail │
│   keyword + LLM        one structured LLM call                         scope/safety │
└───────────────────────────────────┬─────────────────────────────────────────────┘
                                     ▼
                          triage  (deterministic floor + reasoning agent, clamped)
                                     ▼
                          respond:  compose (RAG + reasoning model) → critic (review/revise)
                                     │   (acute crisis → deterministic template, no LLM)
                                     ▼
                                 final reply
```

### 4.1 The agents

| Agent | File | Job | Default model | Output |
|-------|------|-----|---------------|--------|
| **Safety / Crisis** | `analysis.py` | risk of self-harm/suicide/danger; keyword fast-path **+** LLM, takes the more severe | `llama-3.1-8b-instant` | `risk_level`, `requires_human`, `signals` |
| **Signals** | `analysis.py` | mood, valence, sarcasm/tone, clinical themes, health/lifestyle cues, intent, 1-line summary — in **one** structured call | `llama-3.1-8b-instant` | `MessageSignals` |
| **Guardrail** | `guardrails.py` | keep in scope; classify self-harm-methods / harm-to-others / off-topic / jailbreak; don't muzzle genuine distress | `openai/gpt-oss-safeguard-20b` | `GuardCategory`, `allowed` |
| **Triage** | `triage.py` | fuse signals → level of care | `openai/gpt-oss-20b` (reasoning) | `TriageDecision` (action + rationale + confidence) |
| **Composer** | `responder.py` | the main "thinking" responder; RAG-grounded, phase-aware, empathetic | `openai/gpt-oss-120b` (reasoning) | the reply text |
| **Critic** | `critic.py` | review the draft for safety/empathy/scope/naturalness; rewrite if needed | `qwen/qwen3.8-27b` (reasoning) | approve, or a revised reply |
| **Profile Updater** | `profile.py` | fold the exchange into the rolling Profile Card narrative | `llama-3.1-8b-instant` | `rolling_summary`, `key_facts` |

All models are config-driven (`core/config.py`, overridable via `.env`). Structured
outputs are JSON parsed leniently and validated with Pydantic (`core/llm.py`
`astructured`), so model quirks (string booleans, out-of-vocab enums) don't crash the
flow.

### 4.2 Parallel analysis (fan-out)

The **analyze** node runs the analyzers concurrently with `asyncio.gather`:
- `analyze()` runs **Safety** and **Signals** together.
- The **Guardrail** runs alongside them.

This keeps latency low: instead of 3 sequential calls, it's roughly one round-trip.
The non-safety analyzers are intentionally **collapsed into one structured call**
(Signals) to save tokens/latency; Safety keeps its **own** dedicated call plus a
zero-cost keyword fast-path, because reliability matters more there.

### 4.3 Deliberative triage with a deterministic safety floor

Triage is two layers (`triage.py`):
1. **`decide_floor` — deterministic rules** that can only *raise* the level of care.
   `requires_human` or `risk ∈ {high, critical}` → **`immediate_human`** with **no LLM
   in the loop**. This is the safety guarantee: escalation never depends on a model.
2. **A reasoning agent** (`groq_triage_model`) deliberates *below* that floor and
   proposes an action + rationale + confidence. Its verdict is **clamped** via
   `max(floor, llm)` on the care scale — so the model can argue for **more** support,
   **never less**.

### 4.4 Composer (the main thinking model)

`responder.py` builds a system prompt from: the conversation **phase** (understanding →
reflecting → supporting, by turn count), the **analysis signals**, optional triage
guidance, and **RAG context** (retrieved off the event loop). It then calls the
reasoning model (`groq_reasoning_model`) and strips any `<think>…</think>` blocks.
**Crisis short-circuits**: when risk is high/critical, the reply is a **deterministic,
safe template** with crisis resources — never composed or critiqued by an LLM.

### 4.5 Reply Critic (the second opinion)

`critic.py` runs a *different* thinking model (`groq_critic_model`) over the draft on
four axes — **safety, empathy, scope, naturalness**. If the draft is solid it passes
through untouched; otherwise the critic returns an improved reply and the orchestrator
swaps it in (a single revise pass). Flag-gated by `ENABLE_CRITIC`. This two-model
cross-check is the clearest expression of the "agents working together" thesis.

### 4.6 Why heterogeneous models?

Composer `gpt-oss-120b`, triage `gpt-oss-20b`, critic `qwen3.8-27b`, analyzers
`llama-3.1-8b-instant`, guardrail `gpt-oss-safeguard-20b`. Using *different* models per
reasoning role gives genuine diversity of judgement (a critic from a different family is
more likely to catch the composer's blind spots), lets each role use a model sized to
its job (fast/cheap for analysis, large for composition), and makes the orchestration a
real multi-model system rather than one model in a trench coat.

---

## 5. The Groq LLM layer (round-robin key pool)

Code: `server/brain/core/llm.py`. The system runs **exclusively on Groq** — no Gemini,
no Ollama, no fallback. Free-tier rate limits are overcome by **horizontal key
scaling**:

- **`GroqKeyPool`** holds up to ~10 comma-separated keys (`GROQ_API_KEYS`) and hands
  them out **round-robin** per request.
- On HTTP **429**, that key is parked on a **cool-down** (honouring the provider's
  `retry-after`) and the next key is tried automatically.
- **Transient** (network/5xx) errors retry across keys with a bounded budget.
- When **every** key is cooling, the router raises a **clear, actionable error** — it
  never silently degrades to another provider.

`N` free-tier keys behave like one key with ~`N`× the throughput. The pool exposes
`stats()` (total / available / cooling) — surfaced in the admin **System** panel — and
`index_of()` so the trace can show which key served each call.

**Why Groq-only?** The research interest is *orchestration*, not provider failover.
Groq hosts a wide menu of strong open reasoning models cheaply and fast, so the whole
heterogeneous crew runs on one provider; key round-robin makes the free tier viable for
a demo. Removing fallbacks also keeps behaviour deterministic and the codebase simple.

---

## 6. Orchestration trace (observability)

Code: `server/brain/core/trace.py`. Making the collaboration **visible** is a product
goal, so every request carries a trace:

- A **request-scoped** `AgentTrace` is created at the start of `run_agent` and stored in
  a **`contextvars.ContextVar`** — which is async-safe: `asyncio.gather` copies the
  context per task, so concurrent analyzers tag their own calls without clobbering each
  other.
- The LLM router **auto-records** every call: `{agent, model, key_index, latency_ms,
  ok, note}`. Each agent tags itself via `trace.label("safety"|"composer"|…)`.
- Non-LLM **milestones** are recorded too (keyword fast-path hit, triage clamp, critic
  revision).
- The trace is returned **live** on the API (REST response + WS `agent_message`) but is
  **not persisted** (kept out of message metadata to keep the DB lean). The web app
  renders it as the **Agent Orchestra** panel.

Example:
```
total_ms: 3987 | llm_calls: 6 | agents: [composer, critic, guardrail, safety, signals, triage]
  signals    llama-3.1-8b-instant           key#1  511ms  ok=True
  safety     llama-3.1-8b-instant           key#1  466ms  ok=True
  guardrail  openai/gpt-oss-safeguard-20b   key#1  612ms  ok=True
  triage     openai/gpt-oss-20b             key#1  938ms  ok=True
  composer   openai/gpt-oss-120b            key#1 5732ms  ok=True
  critic     qwen/qwen3.8-27b                 key#1 1538ms  ok=True
  event: safety - keyword fast-path hit: low
  event: critic - approved draft as-is
```

---

## 7. RAG (retrieval-augmented grounding)

Code: `server/brain/rag/`. Optional grounding for the composer:
- **Embeddings**: local `all-MiniLM-L6-v2` (384-dim) — free, offline, preloaded at
  startup so the first chat isn't slow.
- **Store**: Pinecone (index `psychology-agent-384`). Ingestion handles PDFs and a
  counseling-JSONL dataset.
- **Retrieval** runs **off the event loop** (`asyncio.to_thread`) inside the composer,
  and the retriever handles both chunk schemas (`text` and `question/response`).
- **Graceful absence**: with no Pinecone key / `pinecone-client` not installed,
  retrieval is skipped and the composer still replies — grounding is simply absent.

---

## 8. The backend service (API, auth, RBAC)

Code: `server/app/`. One FastAPI app (`app/main.py`) that hosts the brain in-process.

- **Auth** (`utils/security.py`, `services/auth.py`): username/password + **anonymous**
  accounts, hashed with bcrypt, **JWT** bearer tokens (24h). `JWT_SECRET` is required;
  a validator refuses weak/default secrets when `ENVIRONMENT=production`.
- **RBAC** (`api/deps.py`): `get_current_user` (validates token, loads user, checks
  `is_active`), plus `require_role(...)`, `require_admin`, and
  `require_verified_professional`. WebSocket handlers re-check the user exists + is
  active.
- **In-process brain bridge** (`services/brain.py`): adds `server/brain` to `sys.path`,
  exposes `process_message`, `to_metadata` (lean, persisted), `to_orchestration` (live
  trace), `refresh_profile_narrative`, and `key_pool_stats`.
- **Rate limiting** (`utils/ratelimit.py`): a per-user sliding-window limiter
  (30 msgs/min) on the expensive chat path (REST → 429; WS → a gentle slow-down notice).
- **WebSocket manager** (`utils/websocket.py`): per-user connection registry + a
  professional escalation feed; all payloads are encoded with `jsonable_encoder` and
  per-socket sends are isolated so one dead socket can't break a broadcast.

API surface (44 routes) lives under `/api/v1/`: `auth`, `chat` (REST + WS), `users`,
`profile` (+ mood journal), `consent`, `professionals`, `admin`, `appointments`. Browse
them at `/docs`.

---

## 9. Data model

MongoDB collections (`server/app/models/`):

| Collection | Purpose | Key fields |
|------------|---------|------------|
| `users` | accounts | `username`, `hashed_password`, `role` (user/professional/admin), `is_verified`, `is_anonymous`, `is_active` |
| `sessions` | chat sessions | `session_id`, `user_id`, `crisis_detected`, `escalated_to_professional`, `human_controlled`, `taken_over_by` |
| `messages` | transcript | `session_id`, `sender_type` (user/agent/professional), `content`, `metadata` (mood, crisis_level, triage, …) |
| `profiles` | rolling Profile Card | `user_id`, `rolling_summary`, `current_risk`, `mood_trend[]`, `issue_categories[]`, `key_facts[]` |
| `mood_logs` | self-logged check-ins | `user_id`, `mood`, `valence`, `note`, `at` |
| `consents` | sharing grants | `owner_user_id`, `professional_id`, `scope[]` (profile/transcript), `expires_at`, `revoked` |
| `share_tokens` | time-limited share codes | `owner_user_id`, `token`, `scope[]`, `expires_at` |
| `access_logs` | audit of data reads | `accessor_id`, `accessor_role`, `owner_user_id`, `resource`, `at` |
| `escalations` | crisis handoff queue | `session_id`, `user_id`, `status` (open/claimed/closed), `claimed_by` |
| `appointments` | bookings | `user_id`, `professional_id`, `preferred_date`, `status` (requested/confirmed/declined/cancelled) |

---

## 10. Profile Card & the Profile Updater agent

Every user has a **private** rolling Profile Card (`profiles`). After each turn the
backend (`services/profile.py`) merges **deterministic** signals (mood trend, issue
categories, current risk) and runs the **Profile Updater agent**
(`brain/core/profile.py`, an LLM using the same Groq pool) to refresh the **narrative**
fields — a 2–4 sentence rolling summary and a short list of durable key facts. Updates
are best-effort and never block or break the chat. Users also self-log moods (a **mood
journal**). The card powers the user's `/profile` view and, with consent, the
clinician's view of a client.

---

## 11. Consent, privacy & data deletion

Cards and transcripts are **private by default** (`services/consent.py`):
- A user **grants** a specific professional access to `profile` and/or `transcript`
  scope (optionally time-limited), or mints a **share token** a clinician **redeems**
  into a grant. Grants are **revocable** anytime.
- **`has_consent(...)`** is the single gate the professional API must pass before any
  read; **`log_access(...)`** records every read, and the user can see **who accessed
  their data** (`/consent/access-logs`).
- **Right to be forgotten** (`services/account.py`): `DELETE /users/me` wipes the
  account and every record tied to it — sessions, messages, profile, mood logs,
  consents, share tokens, access logs, escalations, appointments — returning
  per-collection deletion counts.

---

## 12. Human handoff (escalation & live takeover)

When triage decides **`immediate_human`** (`services/escalation.py`):
1. An **escalation** is queued (idempotent — one open/claimed per session) and
   connected clinicians are **notified live** over the professional WebSocket feed.
2. A verified clinician **claims** it: the session is marked `human_controlled` with
   `taken_over_by`, the **bot steps back**, and a `control` event is pushed to the
   member so the "a clinician has joined" banner appears immediately.
3. **Live relay**: while taken over, the member's messages (REST + WS) are relayed
   straight to the clinician; the clinician's replies are saved as `professional`
   messages and pushed live to the member. A re-check before the bot replies prevents a
   double response if a takeover lands mid-compose.
4. The clinician **closes** the escalation → control returns to the bot (a `control`
   event flips the banner off). Crisis resources are shown to the member throughout.

---

## 13. Safety design

Safety is layered and, where it matters, **deterministic**:
- **Keyword fast-path + LLM** for crisis — the more severe wins; a malformed LLM
  response can never lower the keyword floor.
- **Deterministic triage floor** — acute risk escalates with no model in the loop.
- **Crisis templates** — high/critical replies are fixed, safe, resource-bearing text;
  never composed or critiqued by an LLM.
- **Guardrail agent** — blocks self-harm-methods / harm-to-others / jailbreak /
  off-topic, *without* refusing genuine distress (expressing suicidal feelings is "ok"
  and handled supportively; asking *how* to self-harm is not).
- **Disclaimer** — "support, not medical advice or diagnosis" shown in the UI.
- **Rate limiting** — guards the expensive path against abuse/runaway loops.
- **Evaluation harness** (`server/brain/eval/`) — 7 safety/quality scenarios with
  range-based invariants (suicidal intent → must escalate; ordinary venting → must not),
  run online (LLM) or offline (keyword net). CI runs the offline net on every push.

---

## 14. The frontend

Code: `web/`. Next.js (pages router) + TypeScript + Tailwind, designed as a **calm
clinical** product (sage-tinted palette; Bricolage Grotesque / Inter / IBM Plex Mono;
responsive; visible keyboard focus; reduced-motion respected).

- **Typed API client** (`src/lib/api.ts`) covers the whole backend; **`AuthProvider`**
  (`src/lib/auth.tsx`) holds the session and role-aware route guards.
- **Pages by role**: landing · login/register (member/clinician + anonymous) · `chat` ·
  `profile` · `appointments` · `pro` (clinician dashboard) · `admin`.
- **The signature**: the **AgentOrchestra** component renders the live orchestration
  trace — the crew of thinking agents, their models, key#, and latency — making the
  thesis tangible.
- **Realtime**: chat runs over a WebSocket (with reconnect + a "connection lost" banner);
  the clinician dashboard subscribes to the escalation feed and drives live takeover.

---

## 15. Key design decisions & trade-offs

| # | Decision | Why |
|---|----------|-----|
| D1 | **Brain in-process in the backend** (not a separate service) | Auth + DB always enforced; no internal network to secure; one deployable. The standalone agent server was removed. |
| D5 | **Groq-only, multi-key round-robin** (no Gemini/Ollama fallback) | Focus is orchestration, not failover; Groq hosts the whole heterogeneous crew cheaply; key round-robin makes the free tier viable; deterministic behaviour. |
| D6 | **Deepen LangGraph** (over CrewAI/AutoGen) | LangGraph is already a real multi-agent framework, keeps **deterministic** crisis safety, and preserves the custom key-pool + trace. CrewAI/AutoGen want to own the LLM client and weaken safety determinism. |
| — | **Heterogeneous thinking models per role** | Diverse reasoners cross-check better; size each model to its job. |
| — | **Deterministic safety floor + clamped LLM triage** | Escalation must never depend on a model; the model may only raise care. |
| — | **Consent-gated sharing + access logs** | Privacy is the default on a health product; the user is always in control and access is auditable. |
| — | **One merged Python service / one requirements file** | Simpler build and deploy now that the brain is in-process. |

(Full history and dated decisions live in `plan.md`.)

---

## 16. Limitations & future work

**By design (for the demo):**
- The rate limiter and WebSocket presence are **in-process** (single instance) — fine
  for one backend; use Redis to scale horizontally.
- **Anonymous** accounts have no recovery — clearing the browser starts a new guest.
- Crisis resources are currently **India-centric** (Tele-MANAS); region should be
  derived from the user/config.
- RAG is **optional**; without Pinecone, grounding is skipped.

**Deferred (low demo value / infra):** multilingual, voice/video, deployment automation
(Vercel + Render/Fly), encryption-at-rest review (e.g. Mongo Atlas), and external
observability (e.g. LangSmith).

---

*For setup and run instructions, see [`RUN.md`](RUN.md). For the manual test plan, see
[`TESTING.md`](TESTING.md). For the running plan/decision log, see [`plan.md`](plan.md).*
