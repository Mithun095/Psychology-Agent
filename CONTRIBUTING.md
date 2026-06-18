# Contributing to Psychology Agent

Thanks for helping out. 💚 This is a research project; keep changes small,
well-described, and verified.

## Layout

```
backend/        # one Python service
  app/          # FastAPI API (routes, services, models, utils)
  brain/        # the multi-agent brain (run in-process by app/services/brain.py)
web/            # Next.js frontend
```

There is no separate agent service — the brain is a package imported by the backend.

## Workflow

- Branch off `main` (e.g. `feat/...`, `fix/...`); don't commit straight to `main`.
- **Commit per feature** with a clear message: `type: description`
  (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`).
- Open a PR into `main` and describe what changed and how you tested it.

## Before you push — verify

```bash
# Web typecheck + build
cd web && npm run build

# Agent safety net (offline; no Groq key needed)
cd backend/brain && python eval/run_eval.py --offline

# Full agent eval (needs a Groq key in .env)
cd backend/brain && python eval/run_eval.py        # expect 7/7

# Backend imports cleanly
cd backend && python -c "import app.main"
```

CI runs the web build and the offline eval on every push to `main`/`rebuild`.

## Notes

- **Secrets** live only in `.env` (gitignored). Never commit real keys; update
  `.env.example` with placeholders when you add a setting.
- **Safety first.** Changes to crisis detection, the guardrail, or triage must keep
  the eval green — add a scenario to `backend/brain/eval/scenarios.py` when you change
  that behavior.
- See [`README.md`](README.md) for architecture and [`TESTING.md`](TESTING.md) for the
  full manual test plan.
