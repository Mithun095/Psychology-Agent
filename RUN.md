# RUN — How to run Psychology Agent

The app runs natively on Linux, macOS and Windows (no Docker). One launcher at the repo
root, `run.py` (standard library only), sets it up, starts it and checks it; `run.sh` is a
bash wrapper around it. If this file and `run.py` ever disagree, `run.py` is right.

---

## 0. TL;DR

**Linux / macOS:**
```bash
./run.sh setup     # first time: venv, Python + web deps, RAG models, .env
# put a Groq key in .env (GROQ_API_KEY_1=gsk_...)
./run.sh           # start API + web; Ctrl+C stops both
./run.sh check     # optional: verify everything (PASS/FAIL per step)
```

**Windows** (PowerShell):
```powershell
py run.py setup
# put a Groq key in .env (GROQ_API_KEY_1=gsk_...)
py run.py
py run.py check
```

Then open **http://localhost:3000** and click **"Start talking"**.
`python run.py <command>` works the same as `./run.sh <command>` on every OS.

---

## 1. What the project is

A multi-agent mental-health **triage companion** ("Aria"). The browser app (`web/`)
talks to one Python service (`server/`) that runs a **multi-agent brain**
(`server/brain/`) in-process. The brain is a crew of "thinking" agents on Groq that
analyse each message, decide the level of care, write a reply, and review it, and
escalate to a human when needed. Data lives in MongoDB; RAG uses Pinecone if configured,
otherwise a local Chroma + BM25 index.

```
Browser ──HTTP/WebSocket(JWT)──►  server/ (FastAPI)
                                    ├── app/    REST + WS + auth + RBAC
                                    └── brain/  LangGraph multi-agent brain (in-process)
                                         │            │
                                    MongoDB        Pinecone or local index (RAG)  +  Groq (LLM)
```

---

## 2. Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| **Python** | 3.11+ (3.11 preferred, it is what Render runs) | Windows: install from python.org; `py` launcher is used. |
| **Node.js** | 18+ (20 LTS recommended) | Includes `npm`. |
| **MongoDB Community Server** | any current | Runs as a local service on `127.0.0.1:27017`. Or use a MongoDB Atlas URL instead. |
| **Git** | any | To clone the repo. |

Install and start MongoDB:
- **Windows:** install "MongoDB Community Server" (MSI) and keep **"Install as a Service"** ticked.
- **Ubuntu:** add MongoDB's apt repo ([instructions](https://www.mongodb.com/docs/manual/administration/install-on-linux/)), then
  `sudo apt install mongodb-org && sudo systemctl enable --now mongod`.
- **macOS:** `brew tap mongodb/brew && brew install mongodb-community && brew services start mongodb-community`.
- **Atlas instead:** put the Atlas connection string in `DATABASE_URL` in `.env`.

You also need at least one **Groq API key** (free): <https://console.groq.com> → **API Keys**
→ **Create API Key** (starts with `gsk_`). Groq is the only LLM provider. Keys from several
accounts can be pooled; the app round-robins across them (N keys ≈ N× throughput).

**Optional:** a Pinecone index named `psychology-agent-384` (dimension 384, cosine) for
RAG. Without it the app uses its local index.

---

## 3. Get the code and set up

```bash
git clone https://github.com/Mithun095/Psychology-Agent.git
cd Psychology-Agent
./run.sh setup          # Windows: py run.py setup
```

`setup` does:
1. creates `server/venv` with Python 3.11+ (Linux/macOS: `server/venv/bin/python`,
   Windows: `server\venv\Scripts\python.exe`);
2. installs CPU-only torch (Linux only, to skip the CUDA libraries), then `server/requirements.txt`;
3. pre-downloads the RAG embedding and reranker models;
4. runs `npm install` in `web/`;
5. creates `.env` from `.env.example` if it is missing, with a random `JWT_SECRET`;
6. tells you if a Groq key is missing or MongoDB is not reachable.

It is safe to re-run (e.g. after `requirements.txt` or `package.json` changes).

---

## 4. Configure `.env`

`.env` sits at the repo root and is **gitignored**. After `setup`, the minimum is a Groq key:

```env
GROQ_API_KEY_1=gsk_...
GROQ_API_KEY_2=gsk_...          # more keys = more throughput
# or one comma-separated line:  GROQ_API_KEYS=gsk_a,gsk_b
```

Other settings you may want:

```env
DATABASE_URL=mongodb://localhost:27017/psychology   # or a MongoDB Atlas URL
SERVER_PORT=8000                                    # API port (default 8000)
ADMIN_BOOTSTRAP_SECRET=pick-something               # needed to create the first admin (§7)
PINECONE_API_KEY=...                                # optional RAG
ENVIRONMENT=development                             # production turns off --reload
```

Per-role model overrides and orchestration toggles are documented in `.env.example`.

---

## 5. Run it

```bash
./run.sh            # Windows: py run.py
```

This checks that MongoDB answers and the ports are free, then starts:

| Process | Command it runs | URL |
|---------|-----------------|-----|
| API (+ in-process brain) | `uvicorn app.main:app --host 127.0.0.1 --port $SERVER_PORT` (`--reload` in development) | http://localhost:8000 (docs at `/docs`) |
| Web | `next dev -p 3000 -H 127.0.0.1` | http://localhost:3000 |

It waits until both answer, prints `Ready.`, and **Ctrl+C stops both**. The first start
builds the local RAG index, which takes **1–3 minutes**; later starts are quick (an
interrupted first build is finished on the next start). Both listen on 127.0.0.1 only.

On **Windows** the API's log opens in its own window: uvicorn's `--reload` restarts its
worker with a console-wide Ctrl+C, which would otherwise stop everything. Use PowerShell,
not Git Bash (where Ctrl+C may not reach `run.py`).

To run the two pieces by hand instead (two terminals, Linux/macOS paths):
```bash
cd server && venv/bin/python -m uvicorn app.main:app --reload --reload-dir app --reload-dir brain --port 8000
cd web && npm run dev     # set NEXT_PUBLIC_API_URL if the API is not on :8000
```

---

## 6. Check everything

```bash
./run.sh check      # Windows: py run.py check
```

Prints **PASS/FAIL** per step and exits non-zero if any step fails:

1. **Tools**: venv Python and Node 18+.
2. **Config**: a Groq key in `.env` (and a real `JWT_SECRET` if `ENVIRONMENT=production`).
3. **MongoDB**: reachable at `DATABASE_URL`.
4. **Python packages**: the key imports are installed.
5. **API test suite**: `pytest` on a scratch database `psych_test`.
6. **Crisis safety net**: the offline keyword eval (`server/brain/eval/run_eval.py --offline`).
7. **Web type check**: `tsc --noEmit`.
8. **Web production build**: `next build` (into `.next-check`, so a running `next dev` is not disturbed).
9. **Live smoke test**: boots the API on a scratch database `psych_smoke` and the production
   web build, checks `/health`, loads `/`, `/login`, `/register` and `/chat`, registers a
   throwaway user and sends **one benign chat turn through Groq**. The scratch database is dropped afterwards.

Steps 5 and 9 are skipped if MongoDB is not reachable. `check` needs a Groq key and makes one real Groq call.

### Running tests by hand

```bash
cd server && venv/bin/python -m pytest tests -q
```
The tests default to `mongodb://localhost:27017/psych_test` and refuse to run against
the database named `psychology`. Agent evals (from the repo root):
```bash
server/venv/bin/python server/brain/eval/run_eval.py --offline   # keyword safety net, no Groq key
server/venv/bin/python server/brain/eval/run_eval.py             # full scenarios, needs a Groq key
```

---

## 7. First-run setup (create the admin, verify a clinician)

Members and anonymous guests work immediately. To exercise the **clinician** and
**admin** roles you need one admin (who verifies clinicians). Set
`ADMIN_BOOTSTRAP_SECRET` in `.env` and restart, then:

```bash
# 1) Register an admin-to-be (normal account) in the web app, or via API:
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"boss","password":"secret123"}'

# 2) Promote them to admin using ADMIN_BOOTSTRAP_SECRET from your .env:
curl -X POST http://localhost:8000/api/v1/admin/bootstrap \
  -H "Content-Type: application/json" \
  -H "X-Bootstrap-Secret: <ADMIN_BOOTSTRAP_SECRET>" \
  -d '{"username":"boss"}'

# 3) Sign in as "boss" → /admin → verify any clinician who registered.
```

A clinician registers via the web app (**Register → "I'm a clinician"**), then waits
on the **pending** screen until the admin verifies them at `/admin`.

---

## 8. Take it for a spin (suggested click-through)

1. **Member:** Landing → **Start talking** → say *"work has been crushing me and I can't sleep."* Watch the **Agent orchestra** panel light up (Safety → Signals → Guardrail → Triage → Composer → Critic) and the trace (models, key#, latency).
2. **Crisis path:** say something acutely unsafe → a red **crisis banner** appears and an escalation is queued.
3. **Profile:** `/profile` → your rolling card, **mood journal**, and a **share code** to give a clinician.
4. **Clinician:** verified clinician → `/pro` → **Queue** (live) → **Take over** an escalation → chat with the member in person → **Hand back**.
5. **Appointments:** member `/appointments` book a clinician → clinician confirms on `/pro` → **Sessions** tab.
6. **Admin:** `/admin` → **System** metrics + verify/revoke clinicians.

Full step-by-step with expected results: see **`TESTING.md`**.

---

## 9. Production hosting

Hosting never used Docker and is unchanged:
- **API: Render**, from `render.yaml` (Dashboard → New → Blueprint). Native Python 3.11.9
  runtime, root `server`, installs `server/requirements-render.txt`.
- **Web: Vercel**, root directory `web`, env `NEXT_PUBLIC_API_URL=<the Render URL>`.
- **Database: MongoDB Atlas**, its URL in Render's `DATABASE_URL`.
- **Demo: Hugging Face Gradio Space** in `space/` (brain only, no database or login); push with
  `space/deploy.sh <hf-user>/<space>`. See `space/README.md`.

---

## 10. Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| **`port 8000 ... is already in use`** | Another process (or a running copy of the app) has the API port. Stop it, or set `SERVER_PORT=8001` in `.env`. |
| **`port 3000 for the web is already in use`** | The web port is fixed at 3000. Stop whatever is using it (e.g. an old `next dev`). |
| **`MongoDB is not reachable`** | Start the service: Windows `services.msc` → "MongoDB Server" → Start; Ubuntu `sudo systemctl start mongod`; macOS `brew services start mongodb-community`. Or fix `DATABASE_URL`. |
| **First start is slow** | The first boot builds the local RAG index: 1–3 min. Later starts are quick. |
| **`server/venv is missing` / `web/node_modules is missing`** | Run `./run.sh setup` (Windows: `py run.py setup`). |
| **Folder copied from Linux/macOS to Windows (or back)** | Just run setup again: it notices a `server/venv` or `web/node_modules` made on another OS and rebuilds it. |
| **`Python 3.11+ not found`** | Install Python 3.11 from python.org (on Windows the `py` launcher finds it). |
| **Chat says "Connecting…" forever** | The API isn't reachable. Is it up (`/health`)? If you started the web app by hand, is `NEXT_PUBLIC_API_URL` right? |
| **Replies error / "All Groq keys…"** | Bad or rate-limited key. Check the keys in `.env`; add more; the **admin → System** panel shows `Groq keys: N/N available`. |
| **Admin bootstrap returns 403** | `ADMIN_BOOTSTRAP_SECRET` is empty in `.env`, or the `X-Bootstrap-Secret` header doesn't match. Set it and restart. |
| **Clinician stuck on "pending"** | No admin verified them yet. Bootstrap an admin (§7) and verify at `/admin`. |
| **CORS error in browser** | Only `http://localhost:3000` is allowed by default. Add your origin via `CORS_ORIGINS` in `.env` (a JSON list, e.g. `["http://localhost:3000","http://127.0.0.1:3000"]`). |
| **`429 / sending too quickly`** | Rate limiter (30 msgs/min/user). Wait a moment. |

---

## 11. What's where (quick map)

```
run.py / run.sh              # setup | start | check (the launcher)
server/                      # ONE Python service
  app/main.py                # FastAPI entrypoint (uvicorn app.main:app)
  app/api/v1/                # REST + WS routes
  app/services/              # business logic (incl. brain.py = the in-process bridge)
  app/config.py              # settings (reads repo-root .env)
  brain/                     # the multi-agent brain (LangGraph + Groq)
  brain/eval/run_eval.py     # safety/quality harness
  tests/                     # pytest suite
  requirements.txt           # local deps (API + brain); requirements-render.txt for Render
web/                         # Next.js app (src/pages, src/lib/api.ts, src/components)
space/                       # Hugging Face Gradio demo
render.yaml                  # Render blueprint for the hosted API
.env                         # your secrets (gitignored)
```

More depth on *how it all works*: **`ARCHITECTURE.md`**. Full test plan: **`TESTING.md`**.
