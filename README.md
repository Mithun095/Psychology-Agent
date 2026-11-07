# 🧠 Psychology Agent

> A **RAG-based, multi-agent mental-health triage companion** — the *first level
> before a real psychologist*. Multiple specialist **thinking agents** analyse
> every message in parallel and deliberate to produce one empathetic, grounded,
> safety-checked reply.

This is a major engineering **research project**, and its core contribution is the
**orchestration of multiple AI agents** — several different "thinking" models from
[Groq](https://console.groq.com) working together (analysing, triaging, composing,
and critiquing) rather than a single LLM answering alone.

> 📌 **This README is the overview.** Companion docs:
> - **[RUN.md](RUN.md)** — how to run it (fresh clone *and* from this machine), setup, troubleshooting.
> - **[ARCHITECTURE.md](ARCHITECTURE.md)** — the full design: why, how, the orchestration, every component.
> - **[TESTING.md](TESTING.md)** — per-phase manual test checklist.
> - **[plan.md](plan.md)** — the running plan + dated decision log.

---

## 🌟 What it does

- Someone who can't reach a psychologist (night, cost, stigma, no appointment) can
  chat here and be genuinely *heard*.
- A **crew of specialist agents** reads each message in parallel — risk, mood,
  sarcasm/tone, clinical themes, health/lifestyle, intent — then a **triage agent**
  decides the level of care, a **composer** writes the reply, and a **critic**
  reviews it before it is ever shown.
- If a conversation turns **extreme / suicidal**, a deterministic safety floor
  escalates to a human and always surfaces crisis resources.
- Multi-role login: **user · professional · admin** (roles/handoff are on the
  roadmap; see below).

---

## 🤖 The multi-agent brain (the heart)

The brain is a **LangGraph** orchestration that runs **in-process inside the
backend** (behind auth + DB). One user message flows through three stages:

```
  user message
       │
       ▼
┌──────────────────────── analyze (parallel fan-out) ────────────────────────┐
│  safety/crisis   signals (mood·sarcasm·clinical·health·intent)   guardrail  │
└──────────────────────────────────┬─────────────────────────────────────────┘
                                    ▼
                          triage  (thinking model)
                    deterministic safety floor + deliberation
                                    ▼
                         compose (thinking model)
                          RAG-grounded, phase-aware reply
                                    ▼
                          critic  (thinking model)
                       reviews safety/empathy/scope → revise
                                    ▼
                              final reply
```

### Agent roster & models

Each reasoning role runs a **different Groq model on purpose** — the agents
deliberate with genuine diversity, not one model talking to itself.

| Agent | Role | Default Groq model |
|-------|------|--------------------|
| **Safety / Crisis** | risk of self-harm/suicide; keyword fast-path **+** LLM, takes the more severe | `llama-3.1-8b-instant` |
| **Signals** | mood, sarcasm/tone, clinical themes, health/lifestyle, intent, summary (one structured call) | `llama-3.1-8b-instant` |
| **Guardrail** | keeps the bot in scope; blocks self-harm-methods / harm-to-others / jailbreak | `openai/gpt-oss-safeguard-20b` |
| **Triage** | fuses signals → level of care, **deterministic safety floor** + reasoning | `openai/gpt-oss-20b` |
| **Composer** | the main "thinking" responder; RAG-grounded, phase-aware | `openai/gpt-oss-120b` |
| **Critic** | reviews **every composed reply** on safety/empathy/scope/proportionality, one-shot revise (~0.5s; skips only crisis templates, safe redirects and benign smalltalk) | `qwen/qwen3.8-27b` |

All models are swappable via `.env` (see below). Crisis replies are **deterministic
templates** — never composed or critiqued by an LLM, so escalation is guaranteed.

### Triage safety floor

Triage is two layers: a **deterministic floor** (acute risk → `immediate_human`
with no LLM in the loop) and a **reasoning agent** that deliberates below that
floor. The model's verdict is clamped so it can argue for *more* care, never less.

### Orchestration trace

Every request produces a **trace** recording which agent made each LLM call, which
model and which Groq key it used, latency, and outcome — plus milestones (keyword
fast-path, triage clamp, critic revision). It also carries `stages` — how each pipeline
stage resolved (`critic: approved|revised|skipped|timeout`, `triage: llm|deterministic|
floor|fallback`, `composer: llm|fast|template|redirect`), so a UI can tell "ran", "skipped
by design" and "degraded" apart. While a turn runs, the WebSocket streams
`agent_progress` events (`{agent, status}`) as each agent starts and finishes, so the chat
lights up live instead of showing a frozen spinner. The trace is returned on the API (it is
not persisted, to keep the DB lean).

Example (from a real run):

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

## ⚡ Groq-only, multi-key round-robin

The system runs **exclusively on Groq** — no Gemini, no Ollama, no other provider.
To avoid free-tier rate limits, inference is spread across a **pool of up to ~10
Groq API keys** (create them from multiple accounts) consumed **round-robin**:

- Requests rotate across keys; each key is used in turn.
- On HTTP **429**, that key is parked on a short **cool-down** (honouring the
  provider's `retry-after`) and the next key is tried automatically.
- Transient (network/5xx) errors retry across keys with a bounded budget.
- When **every** key is cooling down, the router raises a clear, actionable error
  (there is no silent third-party fallback).

`N` free-tier keys behave like one key with ~`N`× the throughput. Add keys to
`GROQ_API_KEYS` (comma-separated) to scale.

---

## 🛠️ Tech stack

| Component | Technology |
|-----------|------------|
| **Frontend** | Next.js + TypeScript + Tailwind CSS |
| **Backend** | FastAPI (Python) — **hosts the agent brain in-process** |
| **Orchestration** | LangGraph + LangChain |
| **LLM** | **Groq only** (multi-key round-robin; heterogeneous thinking models) |
| **RAG** | Pinecone + local `all-MiniLM-L6-v2` embeddings (384-dim) |
| **Database** | MongoDB |
| **Containerisation** | Docker + Docker Compose (server, web, mongo) |

---

## 📁 Project structure

```
psychology-agent/
├── server/                      # ONE Python service: FastAPI API + the brain
│   ├── app/                      # the web service
│   │   ├── api/v1/               # auth, chat (REST+WS), users, profile, consent,
│   │   │                         #   professionals, admin, appointments
│   │   ├── api/deps.py           # RBAC: require_role / require_admin / require_verified_professional
│   │   ├── services/             # auth, chat, brain(bridge), profile, consent,
│   │   │                         #   escalation, professionals, admin, account, mood
│   │   ├── models/ schemas/ utils/
│   │   └── config.py
│   ├── brain/                    # the multi-agent brain (run in-process by app/services/brain.py)
│   │   ├── core/                 # agent.py (LangGraph) · analysis · triage · responder ·
│   │   │                         #   critic · guardrails · llm (Groq pool) · trace · profile · enums
│   │   ├── prompts/ tools/       # system prompts · crisis/mood tools
│   │   ├── rag/                  # embeddings, ingestion, retriever
│   │   ├── eval/                 # agent safety/quality harness
│   │   └── data/                 # PDFs/datasets (gitignored)
│   ├── requirements.txt          # one merged deps file (API + brain)
│   └── Dockerfile
├── web/                          # Next.js frontend (talks to the backend, never the brain directly)
├── docker-compose.yml            # server · web · mongo
├── .env.example                  # placeholders only
├── README.md  plan.md  TESTING.md
└── .github/workflows/ci.yml
```

---

## 🚀 Setup

### Prerequisites
- Docker + Docker Compose **or** Python 3.11+ and Node 18+ for a native run.
- At least one **Groq API key** (free at [console.groq.com](https://console.groq.com));
  add more to dodge rate limits.

### 1. Configure environment
```bash
cp .env.example .env
```
Edit `.env`:
```env
# Groq ONLY — comma-separated pool (add up to ~10 keys)
GROQ_API_KEYS=gsk_key1,gsk_key2,gsk_key3

# Optional model overrides (defaults live in code):
#   GROQ_FAST_MODEL=llama-3.1-8b-instant
#   GROQ_REASONING_MODEL=openai/gpt-oss-120b
#   GROQ_TRIAGE_MODEL=openai/gpt-oss-20b
#   GROQ_CRITIC_MODEL=qwen/qwen3.8-27b
#   GROQ_GUARD_MODEL=openai/gpt-oss-safeguard-20b
#   ENABLE_CRITIC=true   ENABLE_LLM_TRIAGE=true   ENABLE_TRACE=true

# RAG (optional)
PINECONE_API_KEY=...
PINECONE_INDEX_NAME=psychology-agent-384

# Infra
DATABASE_URL=mongodb://localhost:27017/psychology   # docker uses mongo:27017
JWT_SECRET=change-me-to-a-long-random-string         # python3 -c "import secrets;print(secrets.token_urlsafe(48))"
ENVIRONMENT=development
```

### 2a. Run with Docker (recommended)
```bash
docker compose up --build
```
| Service | URL |
|---------|-----|
| Web (frontend) | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| MongoDB | localhost:27017 |

### 2b. Run natively (dev)
```bash
# Backend = API + brain in one process (one requirements file installs both)
cd server && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Web
cd web && npm install && npm run dev
```
The product path is always **web → backend (authed) → brain (in-process)** — there
is no separate agent service.

---

## 🔌 Key API endpoints (server)

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/v1/auth/register` · `/login` · `/anonymous` · `/ws-ticket` | auth (JWT); ws-ticket trades the JWT for a 60s single-use WebSocket ticket |
| `POST` | `/api/v1/chat/sessions` | create a chat session |
| `POST` | `/api/v1/chat/message` | send a message → reply + analysis + **orchestration trace** |
| `WS` | `/api/v1/chat/ws/{session_id}?ticket=T` | real-time chat (emits the trace per turn) |
| `GET` | `/api/v1/chat/sessions/{id}/history` | transcript + persisted analysis |
| `GET` | `/api/v1/profile/me` | the user's own rolling Profile Card |
| `POST` | `/api/v1/consent/grant` · `/share-token` · `/redeem` · `/{id}/revoke` | user-controlled sharing |
| `GET` | `/api/v1/consent/access-logs` | who accessed your data (audit) |
| `GET·POST` | `/api/v1/professionals/escalations` · `/{id}/claim` · `/{id}/close` | escalation queue + live takeover |
| `GET` | `/api/v1/professionals/clients` · `/clients/{id}/profile` · `/sessions/{id}/transcript` | dashboard (consent/claim-gated, logged) |
| `WS` | `/api/v1/professionals/ws?ticket=T` | real-time escalation feed |
| `POST` | `/api/v1/admin/bootstrap` · `/professionals/{id}/verify` | seed admin · verify clinicians |
| `GET` | `/api/v1/admin/skill-outcomes` | read-only per-skill "did this help?" report (suggested vs self-selected, 95% CIs) |

A `POST /api/v1/chat/message` reply includes: `response`, `mood`, `crisis_level`,
`intent`, `triage_action`, `triage_rationale`, `triage_confidence`, `guard_category`,
`requires_human`, `should_escalate`, `suggested_skill`, the persisted agent `message_id`
(pass it as `message_id` to `POST /skills/practice` when a practice follows a suggestion),
and the live `orchestration` trace.

### Roles, Profile Card & human handoff (Phase 2)

- **Roles:** `user` · `professional` · `admin`. Professionals self-register but stay
  **unverified** until an admin verifies them; the first admin is seeded via
  `POST /admin/bootstrap` with the `X-Bootstrap-Secret` header.
- **Profile Card:** a private, rolling per-user card (summary, mood/risk trend, issue
  categories, key facts) maintained by the **Profile Updater agent** each turn. It also
  keeps typed `(subject, relation, object)` **facts with supersession**: when the user
  updates a fact ("I quit therapy"), the old one is marked `superseded_by` and kept on
  record, and only current facts reach the composer. Supersession is decided in code
  (`brain/core/profile.py:merge_facts`), not by the model.
- **Skill outcome report:** an admin-only, read-only view of how practised DBT skills are
  rated. It never feeds back into `suggest_skill()`, because in-the-moment ratings reward
  whatever feels soothing rather than what helps.
- **Consent:** cards/transcripts are private; a user grants a specific professional
  access (or mints a time-limited share token), revocable anytime, and every read is
  audit-logged.
- **Human handoff:** `immediate_human` queues an escalation and notifies professionals
  live; a professional **claims** it (the bot steps back, messages relay both ways) and
  **closes** it to hand control back.

### Quick test
```bash
# Exercise the brain + agents directly (safety/quality scenarios):
cd server/brain && python eval/run_eval.py        # full run needs a Groq key
# …or just open the web app at http://localhost:3000 and start talking.
```

---

## 🎨 The interface (clean clinical UI)

A calm, role-aware Next.js app — Bricolage Grotesque / Inter / IBM Plex Mono, responsive
and keyboard-accessible. **Themes:** light (Sage) and dark (Night, for late-night use) — a
one-click toggle in the header; first visit follows the device, the choice is remembered. Colours are RGB-channel CSS variables in `web/src/styles/globals.css`; every
text/background pair is WCAG-AA checked, and colour meaning is strict (signal red = crisis
only, warm = human handoff, violet = the thinking agents). Pages by role:

| Page | Who | What |
|------|-----|------|
| `/` landing · `/login` · `/register` | anyone | start anonymously, or sign in / register as **member** or **clinician** |
| `/chat` | members | live chat over WebSocket with the **AgentOrchestra** trace (which agents/models/keys ran, latency), mood/risk chips, triage rationale, crisis banner, disclaimer |
| `/skills` | members | DBT skills library (4 modules, 11 skills) as step-by-step exercises with an optional "did this help?" rating and recent practice; chat shows a **Try a skill** button under replies that carry a `suggested_skill`, opening the same exercise in a modal |
| `/profile` | members | the Profile Card (summary, mood-trend sparkline, themes, key facts) + share controls (mint code, revoke, access logs) |
| `/pro` | verified clinicians | real-time escalation queue, **take over** a session (live transcript relay, respond in person, hand back), gated client cards |
| `/admin` | admins | verify / revoke clinicians |

The **AgentOrchestra** panel is the signature: it shows the crew of thinking agents
collaborating on each reply in real time — the research thesis made visible.

```bash
cd web && npm install && npm run dev   # http://localhost:3000
```

## 🗺️ Roadmap

- ✅ **Phase 0** — stabilise/clean; merge brain into backend; fix RAG; slim compose.
- ✅ **Phase 1** — Groq-only multi-key round-robin; multi-agent brain with
  heterogeneous thinking models; deliberative triage; reply critic; orchestration trace.
- ✅ **Phase 2** — roles + RBAC; admin-verified professionals; Profile Card +
  consent-gated sharing + access logs; escalation queue + live human handoff (backend).
- ✅ **Phase 3** — clean clinical UI: calm role-aware multi-page app (landing, auth,
  chat, profile, clinician + admin dashboards) with a live AgentOrchestra trace
  visualiser, crisis banner, and live human-takeover.
- ✅ **Phase 4** — appointments, mood journal, **agent safety/quality eval harness**
  (`server/brain/eval`, 7/7), admin system metrics, account+data deletion, and CI.
- ⏳ **Deferred** (low demo value / infra): multilingual, voice/video, deployment
  automation, encryption-at-rest review, LangSmith.

> **Testing:** see [`TESTING.md`](TESTING.md) for a full per-phase manual checklist.

---

## 🧾 Changelog — Groq-only multi-agent rebuild

- **Research paper (2026-10).** `docs/paper/` holds the IEEE paper source (LaTeX, verified
  references, TikZ/pgfplots figures). Every number comes from reproducible runs:
  `eval/paper_bench.py` (in the server container), `eval/paper_e2e.py` (live WebSocket),
  `eval/paper_ctrs.py`, `eval/run_eval.py`, `eval/vera_mh.py`, `eval/eval_rag.py` — pace them
  with `EVAL_PACE` on the free tier (per-key tokens/minute and tokens/day limits). Rebuild
  with `python3 docs/paper/make_figures.py && python3 docs/paper/build.py`.
- **Patient summary for the doctor (2026-10).** Every handoff to a clinician carries a short
  referral brief (`core/referral.py`): **Background** (Profile Card history), **This
  conversation** (today's chat), **Why a consultation**, **Risk & safety** (level, ideation
  mentions in the window, plan or not). Written in the background on booking (the chat
  session is passed from the booking modal; only the member's own session is summarised)
  and on every escalation create/raise, then pushed live to the clinician dashboard, where
  it shows on session requests and on escalations before taking over. Factual and
  non-diagnostic by prompt: never upgrades urgency, never mistakes Aria for a clinician,
  never infers gender. Hidden from the member's own appointment list.
- **Graduated suicidal-ideation care (2026-10).** A single keyword no longer triggers the
  crisis template + hotline banner + escalation. Active ideation without a plan ("I want to
  die") is met in conversation: mention 1 → Aria stays calm, asks what's happening and whether
  they're safe (no hotlines), clinician queue flag at **low** priority; mention 2 → same plus
  one gentle helpline/consultant mention, flag raised to **medium**; mention 3 within
  `RISK_MENTION_WINDOW_DAYS` (7) → full escalation (crisis template, banner, **high**
  priority). Mentions are counted per user on the Profile Card, so a page refresh doesn't
  reset them. **Imminent danger is never graduated**: a plan, timeline, note, means,
  method-seeking, or harm in progress escalates on the first message (keyword CRITICAL tier
  + safety-LLM `critical`), as does any ideation turn when the safety LLM is unavailable.
  Policy: `core/triage.escalation_stage`; queue priority shown on the clinician dashboard.
- **Expressive voice (2026-10).** `POST /api/v1/chat/speak` speaks replies with Groq
  Orpheus (`canopylabs/orpheus-v1-english`, voice `TTS_VOICE`, default `hannah`) and a vocal
  direction chosen from the reply's mood — `[warm] [gently]` when the user is low, `[calm]`
  when anxious/angry, `[cheerful]` when they're doing well. `web/src/lib/tts.ts` splits a
  reply into ≤170-char sentence chunks, fetches them in parallel and plays them in order;
  if Orpheus is unavailable (e.g. its Groq terms aren't accepted) it falls back to the
  browser voice with mood-tuned rate/pitch. Guardrail bounded at 2s (emotional p50 ~3.1s).
- **Sub-second greetings (2026-10).** A bare greeting ("hi", "how are you?") with a clean
  keyword net (this turn and the last 3 user turns) skips the three LLM analyzers and makes
  one low-effort composer call: 5–6s → 0.5–0.95s end to end. Memory + RAG lookups now start
  at the top of the turn, overlapping the analyzers. LLM triage is reserved for medium risk
  and up (rules decide none/low instantly). Emotional turns: 5–8s → ~3s.
- **UI refinement + live orchestration (2026-10).** Theme system (Sage/Dawn/Night/Auto,
  AA-checked); the agent orchestra now shows each stage's real outcome and updates live
  over the socket; the critic reviews every composed reply instead of only medium-risk
  turns (it previously looked idle on most messages). Latency: `reasoning_effort=low` for
  triage + signals (triage was truncating and losing ~4.5s), instant key failover instead
  of the SDK sleeping through 20s `retry-after`s, guard bounded at 5s, critic at 4s.

- **Groq-only LLM core.** Removed the Gemini/Google fallback and Ollama entirely.
  New `server/brain/core/llm.py` with a hardened round-robin **`GroqKeyPool`** (up to ~10
  keys, per-key 429 cool-down + `retry-after`, bounded transient retries, clear
  errors, `stats()`/`index_of()` for health & tracing).
- **Heterogeneous thinking models + trace.** New `server/brain/core/trace.py` records the
  full multi-agent collaboration per request (agent · model · key · latency · note).
  Per-role models in config drive genuinely different reasoners across the brain.
- **Deliberative triage.** `server/brain/core/triage.py` now pairs a deterministic safety
  floor with a reasoning-model deliberation, clamped so it can only raise care.
- **Reply critic.** New `server/brain/core/critic.py` — a second thinking model reviews and
  optionally rewrites the composer's draft (gated by `ENABLE_CRITIC`).
- **Repo restructure.** The brain moved from a top-level `agent/` service into
  `server/brain/` (it always ran in-process), `frontend/` → `web/`, the two
  requirements files merged into one, and dead scaffolding (`shared/`, `docs/`,
  `start_project.sh`, the standalone agent server) was removed.
- **API surface.** The backend REST/WS responses expose triage rationale/confidence
  and the orchestration trace; admin metrics report key-pool stats. Persisted message
  metadata stays lean.

---

## 📄 License

MIT — see [LICENSE](LICENSE).

<p align="center"><b>Remember: you are not alone. 💚</b></p>
