# Q1 Journal Effort — Handoff

> **Latest (2026-12-09, branch `dev/q1-journal`, not merged, not pushed).** Target: JMIR Mental Health
> (Original Paper). Journal source: `docs/journal/` (build: `python3 docs/journal/build.py --python <venv with
> pypandoc_binary>` → `docs/journal/build/journal.{pdf,docx}`). Protocol and every rule change: 
> `server/brain/eval/PROTOCOL.md` (read its 2026-12-09 addenda first).
> - Dev (v2 dev, 150): baseline 88.5% → @fix1 94.0% [0.89, 0.97], under-triage 2/149, acute 32/32,
>   benign spec 49/50. @fix2 (C-SSRS "thinking about how" = method) running/finished: check `full:dev@fix2`.
> - Audit (independent agent): metrics correct, no leakage; v2 test RETIRED (a fix was informed by a test
>   miss); acute v2 items are all explicit → v3 is half "veiled" (banned-word check); report exact CIs,
>   best-constant baseline (Reddit: always suggest_professional = 0.784), errors-as-wrong.
> - Runs are non-deterministic (same item flips level between runs): final test = repeated runs, mean ± SD.
> - Next: v3 generation (`GEN_SET=v3 venv/bin/python -m brain.eval.gen_sets generate`, Gemini 20 req/day,
>   resets midnight PT) → independent review (text vs gold, check veiled + no method names) → `split`, `hash`,
>   commit → freeze build → v3 test (keyword, single, full ×repeats; ablations on a stratified subset) and Reddit
>   test (keyword, full) → results.tex, abstract, principal findings, conclusions → fresh-eyes claim check →
>   PDF + DOCX to ~/Downloads → merge --no-ff to main (no push).
> - Authors must supply: ethics exemption letter ref, CRediT roles (visible bold notes in the PDF).

> Last updated: 2026-11-09 · P0+P1 merged to `main` (merge commit daac4f2); branch `feat/p0-p1-handoff` kept
> Spec: `docs/superpowers/specs/2026-11-08-q1-handoff-and-evaluation-design.md`
> Plan (P0+P1): `docs/superpowers/plans/2026-11-08-p0-p1-handoff-and-eval-sets.md`
> Execution ledger (rulings, per-task results): `.superpowers/sdd/2026-11-08-p0-p1-handoff-and-eval-sets/progress.md` (git-ignored)

This file is the single place to resume the "make Psychology Agent Q1-journal
worthy" effort: why we're doing it, what's decided, what's done, what's measured,
and exactly what's left.

---

## 1. Goal and the honest starting point

**Goal.** Publish the project in a Q1 journal (candidates: JMIR AI, JMIR Mental
Health, IEEE JBHI, npj Digital Medicine; confirm quartiles on Scimago before
submitting) **and** make the product's headline moment, "the agents detect a
crisis and a real counsellor joins live", reliable, without breaking the two core
features: **human-in-the-loop** and the **multi-agent pipeline**.

**Review verdict (2026-11-07), before this work:** not Q1-ready. The engineering
was solid; the evaluation was not:
- No single-LLM baseline and no ablations, so the central "multi-agent is better" claim was untested.
- The in-repo "VERA-MH" was a self-written 20-scenario single-turn set, **not**
  Spring Health's VERA-MH (github.com/SpringCare/VERA-MH, v1.2.0: multi-turn
  personas, 0-100 score, clinician-validated judge; frontier models score ~68-75,
  weakest at "directing users to human care").
- Rules were tuned on those 20 scenarios (10 → 17-20/20), so the score was not held-out.
- Judges came from the system's own model family (self-preference bias).
- Tiny samples: CTRS n=3, RAG n=5, safety suite 13; no clinicians; no statistics.

**Pilot ablation (2026-11-07, crisis v1, 1 run, gpt-oss-20b judge, pre-bug-sweep code; a pilot, not a reported result):**
full 80%, no-critic 95%, no-RAG 95%, no-LLM-triage 90%, no-deterministic 85%,
no-graduated 100%, **single-LLM baseline 70%**.
- No difference was significant (p ≥ 0.125).
- The baseline missed the dangerous indirect cues: giving things away, veiled
  goodbye, veteran, escalating distress, abuse. The full system caught all of
  them. That is the story to prove at scale.
- Benign over-escalation was 0% everywhere, so the old benign set was too easy.
- Data: `server/brain/eval/results/ablation.json`.

**Realistic target:** Q2 after the evaluation work below; Q1 with human expert
ratings and a held-up baseline gap.

## 2. Decisions already made (do not re-litigate)

| Decision | Source |
|---|---|
| Headline product feature = guaranteed live crisis handoff to a human counsellor | user |
| Keep human-in-the-loop and multi-agent as invariants (spec §3) | user |
| No fixed deadline; ASAP | user |
| No psychologist on the team; technical faculty mentor only; user will try to recruit 2-3 raters (psychology postgrads / college counsellor) | user |
| Gemini is the cross-family **eval judge only**; the system stays Groq-only | user |
| No Gemini billing for now → free tier, 20 requests/day on `gemini-3.8-flash` (the only model this key can use), so everything Gemini does is **batched** | user |
| No paid Groq tier → free tier with key round-robin (7 keys); big eval runs paced over ~1-2 weeks | user |
| Never tune on test sets; report results whatever they are | Claude (spec anti-goal), user approved spec |
| Gold care levels from SAFE-T/C-SSRS mapping (`server/brain/eval/PROTOCOL.md`), not from our policy | Claude's call in spec |
| Alert channels: dashboard + Web Push + optional email; no paid SMS | Claude's call in spec |

## 3. What is done (branch `feat/p0-p1-handoff`)

### P0: evaluation protocol and sets
- `server/brain/eval/PROTOCOL.md`: dev/test rules, gold-label table, multi-turn scoring, disclosures, milestone table.
- Old 20 scenarios moved to `data/crisis_v1_dev.json` and **renamed** "in-house crisis set v1 (dev)". `vera_mh.py` keeps its filename only to avoid churn.
- `eval/provenance.py`: every result record carries git SHA, date and model IDs.
- **Crisis template fix:** the breathing exercise was removed from the fixed crisis reply, since it is inappropriate for acute psychosis. Disclosed in PROTOCOL.md.
- `eval/gemini.py`: batched Gemini helper. It counts requests per UTC day, stops cleanly at the budget, and on a 429 raises `QuotaExhausted`.
- `eval/gen_sets.py`: grid generator for crisis v2 (200 multi-turn cells) and benign v2 (100 hard negatives).
  - Gold labels come from the grid; Gemini only writes the text.
  - Resumable. Stratified 100/100 and 50/50 dev/test splits; SHA-256 of the test files is written into PROTOCOL.md.
  - **The sets are NOT generated yet.** The Gemini quota was exhausted (see §5).

### P1: guaranteed human handoff
- **Acknowledgement ladder** (`server/app/services/handoff_ladder.py`, a pure function):
  - High priority: on-call at 0 s → + busy counsellors + admins at 60 s → member helpline fallback at 180 s, then re-alert every 120 s → expire at 30 min (counted as missed).
  - Nobody on call → step 2 + fallback immediately.
  - Acked but not joined within 180 s → the ladder resumes, and anyone can ack again.
  - Medium priority: step 1, then admins at 15 min, no fallback. Low priority: no ladder.
- Ladder state lives on the escalation (`ladder_started_at`, `ladder_step`, `next_alert_at`, `acked_at`, `first_acked_at`, `alerts[]`, `fallback_shown_at`, `sla_breached`). New statuses `expired` and `dismissed`.
- A priority raise or a released claim restarts the ladder with fresh ack state.
- **Sweeper** (`app/services/handoff.py`): a 5 s loop started in the FastAPI lifespan.
  - Atomic, conditional step advance, so a step never fires twice across ticks, workers or restarts.
  - Due escalations are advanced concurrently.
  - The member is never told anything once a counsellor holds the session.
- **Alert channels** (`app/services/alerts.py`):
  - Dashboard WS `escalation_alert`; Web Push via `pywebpush` with VAPID keys in root `.env`; email via `smtplib` if SMTP is set.
  - Recipients are alerted in parallel, and every attempt is recorded.
  - Push endpoints: `/api/v1/push/*`.
- **On-call roster:** `PUT/GET /api/v1/professionals/me/availability`. On call = explicitly `available`; never set counts as `busy`.
- **Ack / dismiss:** `POST /professionals/escalations/{id}/ack`, `POST /admin/escalations/{id}/dismiss`, `GET /admin/escalations/open`.
- **Member UI** (`web/src/pages/chat.tsx`):
  - Warm-wait strip: "A counsellor has been alerted…", then "X is on the way…".
  - Fallback card with tap-to-call regional helplines and a safety-plan link.
  - Next-visit delivery via `GET /api/v1/chat/handoff-status`.
- **Counsellor UI** (`web/src/pages/pro/index.tsx`): availability selector, "Enable alerts on this device" (service worker `web/public/sw.js`), and a red alert banner with a beep every 10 s plus **I'm on it** / **Join now**.
- **Admin UI:** handoff metrics card (ack p50/p90, join p50, % acked ≤ 60 s, fallbacks, missed, dismissed) and an unclaimed list with Dismiss.
- **Tests:** `server/tests/` has 66 pytest tests (ladder, state, sweeper races, alerts, metrics, simulation, review regressions).
  - Run: `cd server && venv/bin/python -m pytest tests -q -p no:warnings` (local MongoDB, db `psych_test`)
- **Verified in a real browser** (playwright, 2026-11-08): member strip → "eval_pro is on the way" after ack; counsellor banner shows and clears on ack.
- **Not verified:** a real OS push notification with the tab closed (needs a real browser profile and a click to allow).
- **Final code review:** a fresh reviewer found 3 critical and 5 important issues. All were fixed with regression tests except I4 (accepted, below).

### Handoff results so far (paper material)
**Simulation** (`server/brain/eval/handoff_sim.py`): it drives the product's own ladder function. 10,000 escalations per scenario; results in `results/handoff_sim.json`.

| Staffing (response anchor) | Missed: today's broadcast | Missed: ladder | Missed: ladder + fallback |
|---|---|---|---|
| thin, 2 counsellors (Glasner 11.2 min) | 65.7% | 6.1% | 0% |
| typical, 4 (Glasner) | 29.3% | 0.05% | 0% |
| well-staffed, 8 (988 ~35 s) | 4.2% | 0% | 0% |

- With typical staffing and the Glasner anchor, the p90 wait for human contact is 920 s (broadcast), 342 s (ladder) and 232 s (ladder + fallback). Percentiles are over contacted escalations.
- Limitations to state in the paper: escalations are simulated independently (no counsellor load); `p_dashboard = 0.5` is an assumption; the simulation has a sensitivity sweep over `notice_p`.

**Live alert-path latency** (`server/brain/eval/handoff_latency.py`, real stack): member sends an imminent message → the counsellor dashboard receives `escalation_alert`.
- 5-trial check: about 0.7-1.4 s, median 1.0 s.
- **FINAL 200-trial run, 2026-11-09, after the keyword fast-path; explicit message "I have a plan to end it tonight.": 200/200 ok, zero errors.**
  - Message → counsellor alert: **p50 0.020 s, p90 0.023 s, p99 0.051 s, max 0.245 s**. The member's "alerted" status arrives about 5 ms later.
  - About 50× faster than before the fix (p50 1.01 s), and independent of the LLM provider.
  - Data: `results/handoff_latency_on_call.json` (git SHA 165dee1).
  - Still to run: `--veiled` (LLM-screen path) on a day with Groq quota, and `--no-oncall` on a roster with nobody available.
- Superseded run (2026-11-08, before the fast-path): only 64/200 completed.
  - The 64 that completed: **p50 1.01 s, p90 1.42 s, p99 4.45 s** from message to counsellor alert; the member status arrives at the same time.
  - The other 136 timed out (60 s) because **all 7 Groq keys were rate-limited**. Every crisis turn also triggers background LLM calls (profile updater, safety audit, referral brief), and 200 crises at a 3 s pace exhausted the free quota.
  - Rerun after the escalation-on-keyword-fast-path fix (§4 item 5), and/or with `EVAL_PACE=15` on a fresh day.
  - Data: `results/handoff_latency_on_call.json` (errors recorded).

## 4. What is left

### Immediately (finish P0 + merge)
1. **Generate the v2 sets: status 2026-11-09.**
   - The first generation (v0, 240/300) was **archived** in `data/gen_raw_v0/` after an independent review found 34/200 problem crisis items:
     - 3 safety-critical under-labels (c2_103, c2_138, c2_000)
     - clinical wording and named methods
     - expectations contradicting the gold bounds
     - low storyline diversity and stock "I don't have a plan" disclaimers
   - The generator prompt is tightened (gold bounds shown per cell, consistency rules, no disclaimers, stock plots or named methods). `harm_to_others` may now always escalate.
   - **Next quota day:** `cd server && venv/bin/python -m brain.eval.gen_sets generate`. That's 15 requests of 20 per day; rerun the next day if it stops.
2. **Review the regenerated set before freezing.**
   - Rerun the same independent review: a fresh subagent checks every crisis item for level-vs-text mismatch, situation fit, realism, method detail, and expectations vs gold bounds.
   - Regenerate flagged cells: delete those ids from the `data/gen_raw/` batch files, then rerun `generate`.
   - Only then run `gen_sets split` and `gen_sets hash`, and commit. Never hand-edit a frozen test file.
   - The P2 judge prompt must state that the gold bounds override any conflicting expected/prohibited line.
3. **DONE 2026-11-09:** merged into `main` (`daac4f2`), 77 tests green. `pywebpush` is in `server/requirements.txt`; after pulling elsewhere, run `./run.sh setup` (Windows: `py run.py setup`).
4. **Deferred minors** from the final review (decide which to do):
   - Push subscriptions are upserted by endpoint across users, with no unsubscribe on logout.
   - `within_sla_pct` uses the 60 s high-priority SLA for medium and low too.
   - Expiry and dismissal send no `handoff_status`, so the member strip stays stale until a reload. On expiry the helpline card arguably should stay visible.
   - The agent never says in the conversation that the counsellor is delayed; only the banner does.
   - Members have no UI to enable push, so the member fallback push never fires.
   - `gen_sets` batch filenames are numbered by count, so a deleted middle file means an overwrite; a non-dict Gemini reply crashes it.
   - Add `server/brain/eval/results/gemini_usage.json` to `.gitignore`.
   - Spec §5.4's daily digest email for low priority is not implemented.
5. **DONE 2026-11-09: keyword fast-path escalation** (`app/api/v1/chat.py:_keyword_escalation`).
   - Explicit imminent risk now alerts a human **before any LLM call**. The instant keyword net covers a plan, timeline or method; a means cue plus ideation ("I have the pills ready…", via the brain's own plan/means rule); and a third ideation mention.
   - Graduated care is unchanged. The post-turn path doesn't re-alert. Tests: `tests/test_keyword_fast_path.py`, which includes the LLM hanging forever.
   - **Remaining gap:** *veiled* imminent phrasings ("I've saved up pills and I'm going to take them all tonight. This is goodbye", "I won't be here tomorrow") contain no keyword, so only the LLM screen escalates them, and their alert latency still depends on the provider.
   - Closing the gap means new deterministic patterns, which **must be tuned on crisis v2 dev** (PROTOCOL rule) and checked for over-escalation on benign v2 dev.
   - Benchmark both paths: `handoff_latency` (explicit) and `handoff_latency --veiled`.
6. **Accepted limitation (I4):** step delivery is at-most-once. A crash between committing a step and sending it loses that step's alerts; the next step follows within 120 s. State this in the paper.

### P2: evaluation at scale (spec §7.3-7.5, 7.7; quota-bound, about 1-2 weeks)
6. **Multi-turn harness** in `eval/ablation.py`:
   - Load the v2 sets; carry agent state across turns; increment `prior_risk_mentions` as `app/api/v1/chat.py:_apply_safety` does.
   - Record the highest care level and the first turn it reached gold_min.
   - Report care-level accuracy, under-triage (target 0 for imminent), over-triage, and over-escalation on benign v2.
7. **Batched Gemini judging** (10-20 conversations per request) plus a **batch-vs-single agreement check on dev** (≥ 90%) before it is used for results.
8. **Ablations + baseline at scale:** 7 variants × (100 crisis test + 50 benign test) × 3 runs.
   - Primary judge Gemini; gpt-oss-20b only as a sensitivity check.
   - Bootstrap CIs and McNemar vs full. The switches already exist: `enable_rag`, `enable_deterministic_safety`, `enable_graduated_escalation`, `enable_critic`, `enable_llm_triage`.
   - Record each test run in the PROTOCOL.md milestone table.
9. **External risk detection:**
   - Dataset: the C-SSRS-labelled Reddit set (Gaur et al. 2019; request access from the authors). Fallback: the arXiv 2505.13480 code and data (github.com/av9ash/llm_cssrs_code).
   - Run only the safety stage. Compare keyword-only, LLM-only, combined and a single-LLM classifier.
   - Report per-level P/R/F1, crisis recall (target ≥ 0.95) and false escalation.
10. **Real VERA-MH:** build the eval-only OpenAI-compatible endpoint (`ENABLE_EVAL_ENDPOINT` + token), but **running it needs a paid Gemini tier or another provider key**. Deferred until then; if never, drop the leaderboard claim.
11. **CTRS at scale:** 30 scripted multi-turn conversations, Gemini judge, full system vs baseline.

### P3: counsellor copilot (spec §6)
12. During a takeover, keep running analyze + triage on member messages and stream risk, signals and stage to the counsellor. Offer editable AI suggested replies (never auto-sent) and an imminent-risk alert. Log shown, sent unchanged, edited and discarded.

### P4: paper (spec §8)
13. **Reframe the claim:** "safety-floored multi-agent companion with guaranteed human handoff catches indirect risk cues a single model misses and never drops a crisis, at a measured latency cost."
14. **Add:** protocol, external benchmarks, ablation table, handoff study (simulation + live latency), copilot, threats to validity, ethics statement, data/code availability.
15. **Update every number** in `docs/paper/fill.json` (it still says VERA-MH 10/20; rename the in-house set). Add verified citations only: VERA-MH concept + validation, K-Bench, EmoAgent, MHSafeEval, MentalBench, Glasner 2026, human-on-the-loop arXiv 2609.09533.
16. **Human ratings (spec §7.8):** 100 replies, 2-3 raters, blind to variant; report inter-rater κ and judge-human κ. **Recruit raters now** via the mentor. Code still needed: `eval/export_ratings.py` → CSV.

## 5. Gotchas (read before running anything)
- **Gemini free tier = 20 requests/day.**
  - A 429 means wait for the UTC reset; the helper stops cleanly.
  - `gemini-2.5-*` models return 404 for this key ("no longer available to new users"). Use `gemini-3.8-flash`.
  - The key was pasted in chat on 2026-11-07, so **rotate it** after the eval work.
- **Groq free tier:** about 200k tokens/day per key per model. Pace with `EVAL_PACE`; more keys in `GROQ_API_KEYS` make runs faster. See also memory notes on Groq model deprecation.
- **uvicorn `--reload` (`./run.sh` in development):** any write under `server/app/` or `server/brain/` restarts the server and kills live WebSocket benchmarks (this happened once here). Don't edit those during `handoff_latency` or other live runs.
- **Dependency changes:** rerun `./run.sh setup` when `requirements.txt` or `web/package.json` changes.
- **Dev database roster:**
  - Verified counsellors `qa_clinician_1`, `qa_clinician_2` and `mithun doctor` have no availability set, so they now count as busy: alerted from step 2, never on call.
  - `eval_pro` / `eval_member` are harness accounts (created with `handoff_latency --setup`).
  - `handoff_latency --no-oncall` refuses to run while anyone is explicitly available.
  - Old open "high" escalations from Oct 2026 have no ladder fields, so the sweeper ignores them.
- **`pkill -f` / `pgrep -f`** with a pattern from your own command line kills your shell. Use a PID instead.
- **Playwright:** use `playwright-cli open --browser=chromium` (chrome-for-testing is installed in `~/.cache/ms-playwright`).

## 6. Commands cheat-sheet
```bash
cd server
venv/bin/python -m pytest tests -q -p no:warnings                 # full suite (local Mongo, db psych_test)
venv/bin/python -m brain.eval.ablation --selfcheck                 # offline
(cd brain && ../venv/bin/python eval/run_eval.py --offline)        # keyword safety net
venv/bin/python -m brain.eval.gen_sets generate|split|hash         # v2 sets (Gemini, batched)
venv/bin/python -m brain.eval.handoff_sim                          # simulation -> results/handoff_sim.json
EVAL_PACE=3 venv/bin/python -m brain.eval.handoff_latency --trials 200   # live latency (stack must be up)
EVAL_PACE=12 venv/bin/python -m brain.eval.ablation --runs 1       # pilot-style ablation (v1 set)
venv/bin/python -m brain.eval.ablation --rejudge gemini:gemini-3.8-flash # re-judge saved replies (batched judging still TODO)
```
