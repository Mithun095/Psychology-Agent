# RUN — How to run Psychology Agent

Everything you need to get the project running: from a **fresh clone** on any
machine, and from **this machine right now** (where the env + dependencies are
already set up). If anything here drifts from reality, the source of truth is
`docker-compose.yml`, `server/requirements.txt`, and `web/package.json`.

---

## 0. TL;DR

```bash
# Fresh clone, with Docker (easiest):
cp .env.example .env          # then put a Groq key in GROQ_API_KEYS
docker compose up --build     # → web http://localhost:3000 · API http://localhost:8000

# From THIS machine right now (Mongo already running, deps already installed):
cd server && brain/venv/bin/python -m uvicorn app.main:app --reload --port 8000   # terminal 1
cd web && npm run dev                                                             # terminal 2
```

Then open **http://localhost:3000** and click **“Start talking”**.

---

## 1. What the project is (1 paragraph)

A multi-agent, mental-health **triage companion** ("Aria"). The browser app (`web/`)
talks to one Python service (`server/`) that runs a **multi-agent brain**
(`server/brain/`) in-process. The brain is a crew of "thinking" agents on Groq that
analyse each message, decide the level of care, write a reply, and review it — and
escalate to a human when needed. Data lives in MongoDB; optional RAG uses Pinecone.

```
Browser ──HTTP/WebSocket(JWT)──►  server/ (FastAPI)
                                    ├── app/    REST + WS + auth + RBAC
                                    └── brain/  LangGraph multi-agent brain (in-process)
                                         │            │
                                    MongoDB        Pinecone (optional RAG)  +  Groq (LLM)
```

---

## 2. Prerequisites

You need **either** Docker, **or** the native toolchain.

| Path | Needs |
|------|-------|
| **Docker** (recommended) | Docker + Docker Compose. That's it — Mongo is included. |
| **Native** (dev) | Python **3.11+**, Node **18+**, and a MongoDB (local or via Docker). |

**Always required:** at least one **Groq API key** (free) — this is the only LLM
provider. **Optional:** a Pinecone key for RAG grounding (the app works without it).

### Get a Groq API key (free, ~1 min)
1. Go to <https://console.groq.com> → sign in.
2. **API Keys** → **Create API Key** → copy it (starts with `gsk_...`).
3. To dodge free-tier rate limits, create keys from **several accounts** and add them
   all (comma-separated). The app round-robins across them — N keys ≈ N× throughput.

### (Optional) Pinecone for RAG
<https://www.pinecone.io> → create a free index named `psychology-agent-384`
(dimension **384**, cosine). Skip this and the app still replies — it just won't add
retrieved knowledge to answers.

---

## 3. Get the code

```bash
git clone https://github.com/Mithun095/Psychology-Agent.git
cd Psychology-Agent
```

---

## 4. Configure the environment (`.env`)

```bash
cp .env.example .env
```

Open `.env` and set the values. **Minimum to run:**

```env
# REQUIRED — the only LLM provider. Comma-separated pool (add up to ~10 keys).
GROQ_API_KEYS=gsk_your_key_1,gsk_your_key_2

# REQUIRED — sign JWTs. Generate one with:
#   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
JWT_SECRET=change-me-to-a-long-random-string

# Lets you create the first admin (see §6). Pick any value.
ADMIN_BOOTSTRAP_SECRET=dev-bootstrap-change-me

# Database. Native = localhost (below). Docker overrides this to mongo:27017 for you.
DATABASE_URL=mongodb://localhost:27017/psychology
ENVIRONMENT=development
```

**Optional (RAG):**
```env
PINECONE_API_KEY=pcsk_...
PINECONE_INDEX_NAME=psychology-agent-384
```

**Optional per-agent model overrides** (sensible defaults live in code):
```env
# GROQ_FAST_MODEL=llama-3.1-8b-instant          # analyzers
# GROQ_REASONING_MODEL=openai/gpt-oss-120b       # composer (thinking)
# GROQ_TRIAGE_MODEL=openai/gpt-oss-20b           # triage (thinking)
# GROQ_CRITIC_MODEL=qwen/qwen3.6-27b             # critic (thinking)
# GROQ_GUARD_MODEL=openai/gpt-oss-safeguard-20b  # guardrail
# ENABLE_CRITIC=true  ENABLE_LLM_TRIAGE=true  ENABLE_TRACE=true
```

> 🔒 `.env` is **gitignored** — never commit it. `.env.example` holds placeholders only.

---

## 5. Run it

### Option A — Docker (recommended)

```bash
docker compose up --build
```

This builds and starts **three** services:

| Service | What | URL |
|---------|------|-----|
| `web` | Next.js frontend | http://localhost:3000 |
| `server` | FastAPI API + in-process brain | http://localhost:8000 |
| `mongo` | MongoDB 7 | localhost:27017 |

- API docs (Swagger): **http://localhost:8000/docs**
- Logs: `docker compose logs -f server` (or `web`).
- Stop: `Ctrl-C`, then `docker compose down` (add `-v` to also wipe the DB volume).
- Code is mounted for hot-reload, so edits to `server/` and `web/` apply live.

### Option B — Native (dev)

Three pieces: **Mongo**, the **server**, the **web** app.

**1) MongoDB** — either run one in Docker:
```bash
docker run -d --name aria-mongo -p 27017:27017 mongo:7
```
…or use a local `mongod` already listening on `:27017`. Make sure `.env`
`DATABASE_URL=mongodb://localhost:27017/psychology`.

**2) Server (API + brain)** — one merged requirements file installs everything:
```bash
cd server
python3 -m venv venv && source venv/bin/activate     # first time
pip install -r requirements.txt                       # first time (installs API + brain deps)
uvicorn app.main:app --reload --port 8000
```
Wait for `✅ Connected to MongoDB`. (First start downloads the local embedding model.)

**3) Web** — new terminal:
```bash
cd web
npm install         # first time
npm run dev          # → http://localhost:3000
```

> The web app reads the API base from `NEXT_PUBLIC_API_URL` (defaults to
> `http://localhost:8000`). Set it if your API runs elsewhere.

---

## 6. First-run setup (create the admin, verify a clinician)

Members and anonymous guests work immediately. To exercise the **clinician** and
**admin** roles you need one admin (who verifies clinicians):

```bash
# 1) Register an admin-to-be (normal account) in the web app, or via API:
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"boss","password":"secret123"}'

# 2) Promote them to admin using ADMIN_BOOTSTRAP_SECRET from your .env:
curl -X POST http://localhost:8000/api/v1/admin/bootstrap \
  -H "Content-Type: application/json" \
  -H "X-Bootstrap-Secret: dev-bootstrap-change-me" \
  -d '{"username":"boss"}'

# 3) Sign in as "boss" → /admin → verify any clinician who registered.
```

A clinician registers via the web app (**Register → “I’m a clinician”**), then waits
on the **pending** screen until the admin verifies them at `/admin`.

---

## 7. Take it for a spin (suggested click-through)

1. **Member:** Landing → **Start talking** → say *"work has been crushing me and I can't sleep."* Watch the **Agent orchestra** panel light up (Safety → Signals → Guardrail → Triage → Composer → Critic) and the trace (models, key#, latency).
2. **Crisis path:** say something acutely unsafe → a red **crisis banner** appears and an escalation is queued.
3. **Profile:** `/profile` → your rolling card, **mood journal**, and a **share code** to give a clinician.
4. **Clinician:** verified clinician → `/pro` → **Queue** (live) → **Take over** an escalation → chat with the member in person → **Hand back**.
5. **Appointments:** member `/appointments` book a clinician → clinician confirms on `/pro` → **Sessions** tab.
6. **Admin:** `/admin` → **System** metrics + verify/revoke clinicians.

Full step-by-step with expected results: see **`TESTING.md`**.

---

## 8. Run the agent safety/quality tests

```bash
# Offline (no Groq key needed — checks the crisis keyword safety net):
cd server/brain && python eval/run_eval.py --offline

# Full run (needs a Groq key in .env) — 7 safety/quality scenarios:
cd server/brain && python eval/run_eval.py        # expect 7/7 passed
```

Other checks:
```bash
cd web && npm run build                  # typecheck + build (10 routes)
cd server && python -c "import app.main"  # backend imports cleanly
```

---

## 9. Running from THIS machine right now

The repo here already has the venvs (`server/brain/venv`) and a filled-in `.env`,
and MongoDB is already listening on `:27017`. So you can skip setup and just start:

```bash
# Terminal 1 — API + brain
cd "/media/mithun/Myth/projects/Psychology Agent/server"
brain/venv/bin/python -m uvicorn app.main:app --reload --port 8000

# Terminal 2 — web
cd "/media/mithun/Myth/projects/Psychology Agent/web"
npm run dev
```

Open http://localhost:3000. (The `server/brain/venv` already has **all** deps —
FastAPI, Mongo driver, LangChain, Groq, etc. — so it can run the whole server.)

To run the brain or eval directly:
```bash
cd "/media/mithun/Myth/projects/Psychology Agent/server/brain"
./venv/bin/python eval/run_eval.py --offline
```

---

## 10. Command cheat-sheet

```bash
# Docker
docker compose up --build         # start all (build)
docker compose up -d              # start detached
docker compose logs -f server     # tail server logs
docker compose down               # stop (add -v to wipe DB)

# Native
uvicorn app.main:app --reload --port 8000   # from server/
npm run dev                                   # from web/

# Health / docs
curl http://localhost:8000/health
open  http://localhost:8000/docs
```

---

## 11. Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| **Chat says "Connecting…" forever** | The API/WS isn't reachable. Is the server up on `:8000`? Is `NEXT_PUBLIC_API_URL` correct? Check the browser console. |
| **`Connection refused` / `MongoDB`** | Mongo isn't running. `docker run -d -p 27017:27017 mongo:7`, or fix `DATABASE_URL`. In Docker, the server uses `mongo:27017` automatically. |
| **Replies error / "All Groq keys…"** | Bad or rate-limited key. Verify `GROQ_API_KEYS`; add more keys; check the **admin → System** panel for `Groq keys: N/N available`. |
| **`pinecone-client not installed` / no RAG** | Expected if you skipped Pinecone — replies still work, grounding is skipped. Install `pinecone-client` + set `PINECONE_*` to enable. |
| **Admin bootstrap returns 403** | `ADMIN_BOOTSTRAP_SECRET` is empty in `.env`, or the `X-Bootstrap-Secret` header doesn't match. Set it and restart the server. |
| **Clinician stuck on "pending"** | No admin verified them yet. Bootstrap an admin (§6) and verify at `/admin`. |
| **Port already in use (3000/8000/27017)** | Stop the conflicting process (`lsof -i :8000`) or change the port. |
| **CORS error in browser** | The API allows `http://localhost:3000` / `http://web:3000` by default (`server/app/config.py` `CORS_ORIGINS`). Add your origin there. |
| **`429 / sending too quickly`** | Rate limiter (30 msgs/min/user). Wait a moment. |

---

## 12. What's where (quick map)

```
server/                      # ONE Python service
  app/main.py                # FastAPI entrypoint (uvicorn app.main:app)
  app/api/v1/                # routes: auth, chat, users, profile, consent,
                             #         professionals, admin, appointments
  app/services/              # business logic (incl. brain.py = the in-process bridge)
  app/config.py              # settings (reads repo-root .env)
  brain/                     # the multi-agent brain (LangGraph + Groq)
  brain/eval/run_eval.py     # safety/quality harness
  requirements.txt           # one merged deps file (API + brain)
web/                         # Next.js app (src/pages, src/lib/api.ts, src/components)
docker-compose.yml           # server · web · mongo
.env                         # your secrets (gitignored)
```

More depth on *how it all works*: **`ARCHITECTURE.md`**. Full test plan: **`TESTING.md`**.
