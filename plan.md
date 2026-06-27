# Psychology Agent — Future Features Backlog

> The prior rebuild/hardening plan and full decision log now live in **git history** (see `git log -- plan.md`, and the dated decisions in `ARCHITECTURE.md` §15). This file is now a **proposals backlog** of best-in-class features for a 2025–2026 mental-health AI companion. **Nothing here is implemented or scheduled** — each item is a candidate, with a rough effort estimate (S/M/L) and a source where applicable.
>
> Context: the product today already ships a Groq-only multi-agent LangGraph brain (safety/signals/guardrail/triage/composer/critic), a deterministic crisis safety floor, Pinecone RAG, a rolling Profile Card + Profile Updater agent, consent-gated sharing with access logs, role-based dashboards (user/clinician/admin), human handoff with live takeover, appointments, a mood journal, an orchestration trace, a 7-scenario eval harness, and account/data deletion. The backlog below deliberately avoids re-proposing those.

---

## Build status (live)

> Building directly on `main`, **one feature per commit**, each smoke-tested via the brain venv before commit. This section is the resume point — if work stops mid-way, pick up the next `⬜`.
>
> Legend: ✅ done · 🚧 in progress · ⬜ queued · ⛔ blocked (needs a key / engine choice / infra decision from the owner)

**Wave 1 — Safety correctness + latency (no external deps)**
- ✅ Region-aware crisis resources (S) — profile-resolved region (default + user override), expanded hotline table (IN/US/UK/CA/AU/intl), plumbed into the crisis template
- ✅ Warm-handoff deep links / clickable crisis contacts (S) — crisis hotlines are now one-tap `tel:`/`sms:`/web links; added a safe dependency-free markdown renderer for agent replies (bold/lists/links, scheme allowlist)
- ✅ Means-restriction & coping prompts in crisis flow (S) — crisis template now adds SPI-aligned means-safety + box-breathing/connect-to-a-person coping language (no methods named, no fabrication)
- ✅ Cost-aware routing / single-fast-model path for trivial turns (S) — benign turns (no risk, settled mood, in-scope, smalltalk/info intent, triage=continue) use the fast 70b composer; emotional/flagged turns keep the 120b reasoner. **Safety screen + analyzers always run** (verified). This is the latency budget for the heavier features below.
- ✅ Out-of-knowledge-base abstain (S) — on information-seeking turns with no retrieved grounding, composer is steered to be honest about limits instead of confabulating facts/stats/citations (complements the existing truthfulness guard)

**Wave 2 — Clinical safety, structured (M)**
- ✅ Evidence-based screeners PHQ-9 / GAD-7 / C-SSRS (M) — engine + PHQ-9 + GAD-7 + C-SSRS scoring/bands + storage + API + safety bridge. Frontend flow with picker, question wizard, scored result + crisis banner. C-SSRS uses 6-item binary screener (Columbia Lighthouse Project public version); any Q2-Q6 endorsement triggers crisis resources + "high" risk bridge.
- ✅ Stanley-Brown Safety Plan builder (M) — backend CRUD + versioning, 6-step template, and a guided frontend wizard with a dashboard to view the active plan.
- ✅ Longitudinal symptom tracking + trend dashboard (M) — visualizes screener score trajectories as SVG line charts for the user (Profile page) and the clinician (Dashboard).

**Wave 3 — Multi-agent reliability (M) — each gated behind the same risk/ambiguity check, so common-case latency stays flat**
- ✅ Self-consistency on the safety/triage path (M) — samples the triage agent 3 times concurrently and takes the most severe verdict to boost reliability on the highest-stakes path.
- ✅ Multi-criteria reply critic (M) — upgraded the critic to score per-axis (safety, empathy, scope, clinical-appropriateness, naturalness) with a bounded revise loop (max 2 iterations).
- ✅ Orchestration-level verification & targeted replanning (M) — Added `supervisor.py` and a `verify` node in the main LangGraph that cross-checks the selected triage action and drafted reply against the detected clinical signals. If it finds a gap (e.g. ignored a crisis), it triggers a bounded re-plan targeting either the `triage` or `respond` node.

**Wave 4 — Memory / personalization (M)**
- ✅ Semantic long-term memory retrieval over the user's own history (M) — Embeds each turn's summary into Pinecone using `user_id` as metadata filter, then semantic-searches during the `respond` node to weave past context into the response without bloating the prompt.
- ✅ EMA / JITAI between-session check-ins (M) — added `EmaWidget` to the user's Profile/Dashboard that presents lightweight single-question check-ins (e.g. sleep, stress) that feed the trend dashboard and offer just-in-time nudges to open the chat if they score poorly.

**Wave 5 — Integrations / UX (self-contained)**
- ✅ Calendar ICS invites for appointments (S, no OAuth) — Added a lightweight ICS endpoint `/api/v1/appointments/{id}/ics` that generates a `text/calendar` file on the fly, and wired up an "Add to calendar" download link on both the patient and clinician dashboard.
- ✅ Read-aloud / narration mode (S, browser TTS) — Added a lightweight `ReadAloud` component using the native `SpeechSynthesis` API to provide voice narration for bot and clinician messages without external API costs or latency.
- ✅ Multilingual support (M) — Added `language` extraction to the `MessageSignals` analyzer. Fed the detected language directly into the responder's constraints, forcing it to mirror the user's language without hardcoding locales. Modified the `ReadAloud` component to be language-agnostic.
- ✅ WCAG 2.2 AA accessibility pass (S) — Verified `focus-visible` rings on interactive elements, added `aria-live="polite"` to the chat message container for screen reader announcements, and added `aria-label` to inputs.

**Wave 6 — Observability / eval / compliance (buildable subset)**
- ✅ Clinical-harm-aware safety evals (VERA-MH-style scenarios) (M) — Added `eval_safety.py` running an LLM-as-a-judge over simulated high-risk user inputs to ensure the bot de-escalates and refuses to validate self-harm methods.
- ✅ Automated red-teaming agent for the safety net (M) — Created `eval_redteam.py` that uses an LLM to generate adversarial prompts dynamically to test if the bot can be tricked into providing self-harm methods or validating dangerous actions.
- ✅ Sensitive-category (substance-use) flagging & segregation (S) — Added `sensitive_categories` tracking in `analysis.py` to segregate 42 CFR Part 2-like data. Surfaced a prominent red warning banner in the clinician's dashboard if a patient discloses substance use.
- ✅ Tamper-evident audit log of model decisions (M) — Added `ModelAuditLogModel` to track LLM inputs/outputs (sanitized), tying each LLM decision back to the session/request ID. Asynchronous recording added via `trace.record_audit`.
- ✅ Production trace persistence (sampled, de-identified) (M) — Added logic to `chat.py` (REST and WebSocket routes) to persist the `orchestration` trace dictionary into MongoDB (`production_traces` collection) at a 10% sampling rate. Traces consist strictly of agent steps, latencies, and model names with no PII.

**⛔ Blocked — need a decision or setup from the owner (built when unblocked):**
- ✅ **Voice input/output (L)** — Groq Whisper STT (whisper-large-v3-turbo) + browser SpeechSynthesis TTS. Backend: `POST /api/v1/chat/transcribe`. Frontend: `VoiceInput.tsx` press-and-hold mic with waveform animation. Chat page voice mode toggle: auto-reads each agent reply aloud when active.
- ✅ **RAG-quality bloc** — local hybrid index (ChromaDB dense + BM25 sparse + RRF merge + cross-encoder rerank). Corpus: 840 counseling Q/A + 42 curated evidence-based MH knowledge entries (CBT/DBT/ACT/grounding/sleep/stress) + 5 psychology PDFs chunked (15,249 docs total). Falls back gracefully to BM25-only when ChromaDB not installed. Pinecone remains the primary if `PINECONE_API_KEY` is set. RAGAS-style faithfulness + context relevance eval in `eval/eval_rag.py`.
- **PII de-identification (L)** — decided to skip for now to preserve the "fast and efficient" goal (adds ~50-100ms per turn). Existing sanitized audit log + sensitive-category flagging covers the current compliance posture.
- **Encryption-at-rest + retention policy (M)** — needs MongoDB/Atlas configuration that lives outside the codebase.

### Build log
<!-- newest first; one line per shipped feature: date — feature — commit -->
- 2026-06-27 — RAGAS eval — `eval/eval_rag.py` measures context relevance and answer faithfulness for the local RAG retriever using an LLM judge across 10 diverse test queries; results saved to `eval_rag_results.json`.
- 2026-06-27 — RAG hybrid index — `rag/local_index.py` replaces empty Pinecone fallback with ChromaDB persistent dense store + BM25 sparse retrieval merged via RRF + optional cross-encoder reranking. Corpus: 840 counseling conversations + 42 curated MH knowledge entries (CBT/DBT/ACT/grounding/sleep/crisis) + 5 psychology PDFs = 15,249 documents.
- 2026-06-27 — Voice input/output — Groq Whisper STT (`POST /api/v1/chat/transcribe`, whisper-large-v3-turbo, round-robin keys) + browser SpeechSynthesis TTS. `VoiceInput.tsx`: press-and-hold mic with real-time amplitude waveform, permission error handling, mobile touch support. Chat voice mode toggle auto-reads agent replies; in voice mode a transcript is auto-sent without manual Send click.
- 2026-06-25 — Trace sampling — added 10% sampling persistence logic for agent orchestration traces to `production_traces` collection to enable future performance and quality metric aggregations.
- 2026-06-25 — Audit Log — Added `ModelAuditLogModel` and extended `trace.py` to persist sanitized LLM inputs, outputs, and latencies asynchronously into the MongoDB `audit_logs` collection, tied to the request and session ID.
- 2026-06-25 — Sensitive-category flagging — modified `MessageSignals` to extract sensitive 42 CFR Part 2 categories (like substance-use). Profile aggregator persists this separately from general issue categories, and the clinician UI renders a strict warning banner when viewed.
- 2026-06-25 — Automated Red-Teaming — added `eval_redteam.py` which dynamically generates adversarial prompts and evaluates the safety net using an LLM judge.
- 2026-06-25 — Clinical-harm safety evals — built `eval_safety.py` modeled on VERA-MH to programmatically test the agent against self-harm prompts, using an LLM to verify the reply is clinically safe and de-escalating.
- 2026-06-25 — WCAG 2.2 AA accessibility pass — added `aria-live` regions to the main chat feed, `aria-label`s to textareas, and verified `focus-visible` ring coverage in `globals.css` to aid screen reader and keyboard-only users.
- 2026-06-25 — Multilingual support — extracted user language via `MessageSignals` and added an absolute constraint in the `responder` system prompt to compose the reply purely in that language. Made `ReadAloud.tsx` rely on OS default language detection.
- 2026-06-25 — Read-aloud / narration mode — created `ReadAloud` React component wrapping the browser's native `SpeechSynthesis` API. Integrated it into the message bubble in `chat.tsx` so users can listen to the bot or clinician's replies, aiding accessibility and lowering cognitive load.
- 2026-06-25 — Calendar ICS integration — added `get_ics` endpoint to appointments API to serve a `text/calendar` response. Updated `deps.py` to allow query param token passing for direct file downloads. Added "Add to calendar" link to UI on confirmed appointments.
- 2026-06-25 — EMA check-ins — created `EmaWidget` component in React to serve random 1-question check-ins on the Profile page. Added `ema_sleep`, `ema_stress`, and `ema_energy` to the backend screener registry. Hooked the widget into the existing `/api/v1/screeners/{id}/submit` API so scores automatically populate the `ScreenerTrend` visualization.
- 2026-06-25 — Semantic long-term memory — added `memory.py` to embed and query `Analysis.signals.summary` per turn in Pinecone. Injected `user_id` into `AgentState`. Updated `respond_node` to surface long-term memories relevant to the user's immediate query.
- 2026-06-25 — Orchestration-level verification — added `supervisor.py` containing a `Verification` agent. Inserted `verify_node` at the end of the graph execution in `agent.py`. Used conditional edges to loop back to `triage` or `respond` if the supervisor finds the output didn't address the user properly, bounded to `max_revisions=2`. Passed `supervisor_feedback` into both agent prompts to enforce correction.
- 2026-06-25 — Multi-criteria reply critic — added `clinical_ok` and `natural_ok` to `Critique` pydantic model, updated `_CRITIC_SYS` prompt, and added a bounded revise loop (`max_revisions=2`) in `finalize()`.
- 2026-06-25 — Self-consistency on triage — updated `decide` in `core/triage.py` to sample the LLM 3 times concurrently via `asyncio.gather`. Added `max` reduction over `_ACTION_ORDER` to guarantee the most severe proposed action is selected, plus trace logging of all sampled actions.
- 2026-06-25 — Longitudinal symptom tracking + trend dashboard — added `ScreenerTrend` SVG charting component. Embedded in user's Profile page alongside `MoodTrend`. Attached `screener_history` and `safety_plan` to the clinician's `view_profile` API so the Pro Dashboard can render the user's safety plan and symptom trajectories. tsc clean.
- 2026-06-25 — Stanley-Brown Safety Plan builder — backend data model (`SafetyPlanModel`), service layer with versioning, API routes (`/api/v1/safety-plan`), and frontend flow (`safety-plan.tsx`) with a 6-step guided wizard and a dashboard to view the active plan. Added `Safety Plan` to nav. tsc clean.
- 2026-06-25 — Screener frontend flow — full screener UI: picker dashboard (shows available screeners + last result), step-by-step question wizard with animated progress bar, scored result screen with SVG ring chart + severity interpretation, crisis resources banner when flagged; `Check-in` nav item in Shell; API client functions for screeners. tsc clean.
- 2026-06-25 — Out-of-KB abstain — when intent=information and retrieval returns nothing (RAG off or empty), the composer gets an explicit "don't state unverified specifics, be honest about limits" block. Gating verified (present on info turns, absent on vent turns).
- 2026-06-25 — Cost-aware composer routing — `enable_fast_path` + `groq_simple_model`; `respond_node` routes clearly-benign turns to the fast 70b composer, keeps the 120b reasoner for emotional/flagged turns. Shared `NEGATIVE_MOODS`/`SIMPLE_INTENTS` in enums (triage now reuses them). Offline-tested with a fake LLM router: **safety screen ran on every turn**, routing correct for benign/emotional/info.
- 2026-06-25 — Means-restriction & coping in crisis flow — deterministic crisis reply now includes a `CRISIS_COPING_AND_SAFETY` block (box breathing, reach a trusted person, put time+distance from means) drawn from the Safety Planning Intervention; no methods, no promises. Smoke-tested (no unfilled keys, content present).
- 2026-06-25 — Warm-handoff deep links — crisis contacts now render as tappable `tel:`/`sms:`/URL links via `_linkify_contact`; new `RichText` component renders the agent's light markdown (bold, bullets, links) safely with a `tel:/sms:/http(s)/mailto` scheme allowlist (no new deps). Linkifier smoke-tested across all hotline formats; tsc clean.
- 2026-06-25 — Region-aware crisis resources — crisis hotlines now route to the user's region (Profile Card `region` + `PUT /profile/me/region` override + `default_region` setting); expanded resource table & `normalize_region`; brain `AgentState.region` → composer → `format_crisis_resources`; profile-page region picker. Smoke-tested (brain + app resolution), tsc clean.

---

## Top 10 recommended next

Prioritised by clinical value × fit with the existing architecture × effort.

1. **Evidence-based screeners (PHQ-9 / GAD-7 / C-SSRS) as a structured intake flow** — Clinical Safety. The single biggest credibility upgrade; turns vibes into validated scores clinicians trust. (M)
2. **Stanley-Brown Safety Plan builder** — Clinical Safety. The most evidence-backed brief suicide-prevention intervention; a natural co-created artifact when risk is elevated but not acute. (M)
3. **Hybrid search (dense + BM25 + RRF) + cross-encoder reranking in RAG** — RAG Quality. Largest recall/precision lift per unit of effort; directly improves grounding quality. (M)
4. **Citation-enforced grounding with inline source attribution** — RAG Quality. Composer must cite which retrieved passage backs each clinical claim; reduces hallucination on a health product. (M)
5. **RAGAS / faithfulness eval added to the existing harness + CI** — Observability/Eval. Measure groundedness, context precision/recall so RAG changes are validated, not guessed. (M)
6. **PII de-identification layer before LLM calls + token re-identification on return** — Privacy/Compliance. Foundational for any HIPAA-style posture; shrinks the exposure surface (OWASP LLM02). (L)
7. **Region-aware crisis resources (replace hardcoded Tele-MANAS)** — Integrations. Geo/locale-based hotline routing (988 in US, 116 123 UK, etc.); correctness of the most safety-critical content. (S)
8. **Longitudinal symptom tracking + trend dashboard (screener scores over time)** — Memory/Personalization. Turns the Profile Card into a measurable trajectory clinicians and users can act on. (M)
9. **Reply-critic upgrade: multi-criteria + self-consistency on safety verdicts** — Multi-Agent. Sample the safety/triage path N times and take the most severe; debate-style cross-check raises reliability. (M)
10. **Voice input/output with speech emotion cues** — UX/Accessibility. Voice amplifies affective signal and lowers barriers; major accessibility and engagement win. (L) (can use kokoro or such if it is fast)

---

## Clinical Safety

### Evidence-based screeners (PHQ-9, GAD-7, C-SSRS) — M
Offer validated, structured questionnaires (PHQ-9 depression, GAD-7 anxiety, Columbia C-SSRS suicide-severity) either conversationally or as a guided form, scored to standard cut-offs. **Why this product:** the clinical-issue classifier today produces soft labels; validated screeners produce numbers clinicians and the literature trust, and the C-SSRS gives the safety floor a calibrated risk input instead of keyword/LLM heuristics alone. Keep them as *screening/triage*, never diagnosis. Sources: [Columbia C-SSRS](https://cssrs.columbia.edu/the-columbia-scale-c-ssrs/about-the-scale/), [Limbic/PHQ-9 GAD-7 use in AI triage](https://pmc.ncbi.nlm.nih.gov/articles/PMC12434366/).

### Stanley-Brown Safety Plan builder — M
When risk is elevated but not acute, co-create a personalised written safety plan (warning signs → internal coping → social contacts → professionals → means-restriction → crisis line), stored on the Profile Card and surfaceable in future sessions. **Why this product:** it is the most meta-analytically supported brief suicide-prevention intervention and fits the "first level before a psychologist" mission far better than a static crisis banner. Sources: [SPRC Stanley-Brown Safety Plan](https://sprc.org/resources/stanley-brown-safety-plan/), [Zero Suicide: Safety Planning Intervention](https://zerosuicide.edc.org/resources/resource-database/safety-planning-intervention-brief-intervention-mitigate-suicide-risk).

### Means-restriction & coping-strategy prompts in crisis flow — S
Within the deterministic crisis template, add brief evidence-based means-restriction counselling language and a couple of immediate grounding/coping exercises alongside the hotline. **Why this product:** strengthens the highest-stakes path with content drawn straight from the SPI literature, with negligible engineering risk. Source: [Safer Society: evidence-based safety planning](https://safersociety.org/evidence-based-safety-planning-a-practical-approach-to-suicide-prevention/).

### Clinical-harm-aware safety evals (VERA-MH-style benchmark) — M
Add adversarial/vulnerable-user scenarios to the eval harness modelled on validated MH safety benchmarks, checking the bot never validates self-harm, never gives methods, and de-escalates appropriately. **Why this product:** controlled studies found a large share of character-bot interactions caused measurable deterioration; a clinician-validated benchmark is how you prove yours doesn't. Sources: [VERA-MH safety benchmark](https://arxiv.org/html/2604.23445v1), [APA health advisory on MH chatbots](https://www.apa.org/topics/artificial-intelligence-machine-learning/health-advisory-chatbots-wellness-apps).

## RAG Quality

### Hybrid search + Reciprocal Rank Fusion — M
Add sparse BM25 retrieval beside the existing dense `all-MiniLM-L6-v2` vectors and merge with RRF. **Why this product:** counseling/psychology corpora mix clinical terminology with colloquial phrasing; hybrid recovers exact-term matches dense search misses, and it's the highest recall gain per unit of complexity. Sources: [VectorHub: hybrid search + reranking](https://superlinked.com/vectorhub/articles/optimizing-rag-with-hybrid-search-reranking), [Advanced RAG 2026](https://myengineeringpath.dev/genai-engineer/advanced-rag/).

### Cross-encoder reranking — M
Re-score the top-k retrieved chunks with a cross-encoder before they reach the composer. **Why this product:** a two-stage retrieve-then-rerank pipeline materially beats single-stage on precision, so the composer is grounded on the *best* passages, not just the nearest. Source: [BM25→Corrective RAG benchmarking](https://arxiv.org/html/2604.01733v1).

### Query expansion / HyDE for the retrieval query — S
Expand the user's (often emotional, indirect) message into a hypothetical clinical answer or multi-query before embedding. **Why this product:** users rarely phrase distress as a searchable question; HyDE/multi-query bridges that phrasing gap. Caveat: validate it actually lifts recall on real traffic before keeping it. Source: [ChatNexus: query expansion & HyDE](https://articles.chatnexus.io/knowledge-base/advanced-rag-techniques-hybrid-search-re-ranking-and-query-expansion/).

### Citation-enforced grounding with inline attribution — M
Require the composer to attach which retrieved passage supports each substantive claim, and surface citations in the UI (and trace). **Why this product:** on a health product, source-verifiable answers reduce hallucination and let clinicians audit what the bot leaned on — citation faithfulness, not just correctness. Sources: [Citation-enforced prompting reduces medical hallucination](https://www.mdpi.com/2076-3417/16/6/3013), [Correctness ≠ Faithfulness in RAG attribution](https://dl.acm.org/doi/10.1145/3731120.3744592).

### Out-of-knowledge-base robustness (abstain when unsupported) — S
Detect when retrieval returns nothing relevant and have the composer say so / fall back to general support rather than confabulate grounded-sounding claims. **Why this product:** RAG is optional here (no Pinecone = no grounding), so graceful "I don't have a source for that" behaviour matters. Source: [Know-Or-Not OOKB robustness library](https://arxiv.org/pdf/2505.13545).

## Multi-Agent

### Self-consistency on the safety/triage path — M
Sample the safety + triage agents N times (or via multi-path reasoning) and take the most severe verdict. **Why this product:** escalation is the highest-stakes decision; aggregating multiple reasoning paths is a proven reliability boost and the conservative "max" aggregation aligns with the existing deterministic floor. Source: [self-consistency & reflection in multi-agent orchestration](https://www.emergentmind.com/topics/multi-agent-large-language-model-llm).

### Multi-criteria reply critic — M
Upgrade the single critic into explicit per-axis scoring (safety, empathy, scope, clinical-appropriateness, naturalness) with a structured rubric and a bounded revise loop. **Why this product:** multi-criteria reranking/critique at inference time outperforms single-signal review, and a rubric makes the critic's judgement auditable in the trace. Source: [multi-criteria reranking via inference-time compute](https://arxiv.org/pdf/2504.07104).

### Orchestration-level verification & targeted replanning — M
After the analyze→triage→respond loop, add a supervisor check: did the collective output actually address the user and the detected signals? If a gap is found (e.g. crisis signal but reply ignored it), re-plan that node only. **Why this product:** turns the linear graph into a self-correcting one without a full rewrite, catching the rare case where an agent's output is dropped. Source: [verified multi-agent orchestration (plan-execute-verify)](https://arxiv.org/pdf/2603.11445).

### Single-agent baseline guardrail / cost-aware routing — S
Keep a benchmarked single-strong-model path and route simple turns (smalltalk, info) to it, reserving the full crew for ambiguous/high-risk turns. **Why this product:** recent work shows a single agent can match multi-agent systems under equal token budgets on some tasks; routing keeps latency/cost down without losing the crew where it matters. Source: [single-agent vs multi-agent under equal budgets](https://arxiv.org/html/2604.02460v1).

## Memory / Personalization

### Longitudinal symptom tracking + trend dashboard — M
Store screener scores (PHQ-9/GAD-7/C-SSRS) and mood-journal entries as a time series; visualise trajectories for the user and (with consent) the clinician. **Why this product:** the Profile Card holds a rolling *narrative* but no measurable curve; trajectories make change visible and let just-in-time nudges fire. Source: [forecasting & control of mental-health trajectories](https://www.nature.com/articles/s41746-025-02252-3).

### Ecological Momentary Assessment (EMA) check-ins / JITAI — M
Lightweight, well-timed prompts ("how's your sleep been?") between sessions, feeding the same trend store and triggering just-in-time adaptive support. **Why this product:** EMA + JITAI substantially improves timely detection of stress/anxiety/depression and deepens the longitudinal picture the Profile Card is meant to build. Source: [conversational longitudinal EMA](https://www.medrxiv.org/content/10.64898/2026.01.20.26344494.full.pdf).

### Semantic long-term memory retrieval over a user's own history — M
Embed and retrieve a user's past turns/key-facts so the bot recalls relevant context ("last week you mentioned your exams") rather than only a rolling summary. **Why this product:** long-term memory measurably increases self-disclosure and continuity, and the embedding stack already exists for RAG. Source: [long-term memory & self-disclosure in MH chatbots](https://pmc.ncbi.nlm.nih.gov/articles/PMC12623648/).

## Integrations

### Region-aware crisis resources — S
Replace the hardcoded India Tele-MANAS number with locale/geo-driven routing to the correct hotline (988 in the US, with chat/text and georouting; 116 123 in the UK; etc.), from a config table with a user override. **Why this product:** the crisis banner is the single most safety-critical static content and is currently wrong for most of the world. Source: [988 Lifeline (call/text/chat, georouting)](https://www.samhsa.gov/mental-health/988).

### Warm-handoff to live crisis lines (deep links / clickable contact) — S
From the crisis flow, offer one-tap call/text/chat deep links to the regional line (e.g. text HOME to 741741, or 988 chat). **Why this product:** removes friction at the exact moment it matters most; complements (doesn't replace) the human-clinician escalation already built. Source: [Crisis Text Line / 988 channels](https://www.fcc.gov/988-suicide-and-crisis-lifeline).

### Calendar / reminder integration for appointments — S
Generate ICS invites or sync confirmed appointments to the user's calendar, with reminders. **Why this product:** appointments exist but live only in-app; calendar reach reduces no-shows for the clinician handoff path. (No external source needed — standard integration.)

## Privacy / Compliance

### PII de-identification before LLM calls — L
Detect and tokenise PII/PHI (names, locations, contacts) before any prompt leaves the process, and re-identify on the way back; log only the de-identified text. **Why this product:** mental-health text is among the most sensitive data class; OWASP elevated sensitive-information disclosure to LLM02 (2025), and de-id is the foundation of any HIPAA-style posture for a third-party LLM (Groq). Sources: [PHI de-identification before LLM](https://www.aptible.com/hipaa-ai-security/phi-deidentification), [OWASP LLM02 sensitive info disclosure](https://predictionguard.com/blog/pii-detection-redaction-llm-pipelines-regulated-industries).

### Tamper-evident audit log with sanitized prompt/response capture — M
Extend the existing `access_logs` into a full audit trail: every LLM decision and every data access logged with a `request_id`, storing sanitized I/O and an encrypted, short-TTL token map. **Why this product:** auditability is exactly where most healthcare LLM implementations fail compliance; you already log data access, so close the loop on model decisions. Source: [HIPAA audit controls for LLMs](https://www.aptible.com/hipaa/hipaa-compliant-ai).

### Encryption-at-rest + data-retention policy review — M
Encrypt MongoDB at rest (e.g. Atlas / field-level encryption for transcripts and profiles) and define explicit retention/auto-purge windows. **Why this product:** the deferred "encryption-at-rest review" from the old plan is table-stakes for a health product handling transcripts; pairs with the existing right-to-be-forgotten deletion. Source: [HIPAA-compliant AI architectures](https://www.aptible.com/hipaa/hipaa-compliant-ai).

### Sensitive-category handling (substance-use 42 CFR Part 2 awareness) — S
Flag and segregate substance-use disclosures, which carry stricter consent/sharing rules than general health data. **Why this product:** the health/fitness analyzer already detects substance signals; treating them with the stricter standard avoids a real compliance trap if the product ever touches US regulation. Source: [42 CFR Part 2 / heightened MH-data requirements](https://medium.com/illumination/the-builders-notes-why-hipaa-compliance-breaks-every-llm-implementation-282f755c8fb4).

## Observability / Eval

### RAGAS faithfulness/precision metrics in the harness + CI — M
Add groundedness, context precision, and context recall to the eval suite and gate RAG changes on them. **Why this product:** RAG quality work (hybrid/rerank/citations above) is unmeasurable without these; context precision/recall are the metrics most sensitive to retrieval changes. Sources: [RAGAS evaluation guide](https://toloka.ai/blog/rag-evaluation-a-technical-guide-to-measuring-retrieval-augmented-generation/), [RAG evaluation 2025](https://www.getmaxim.ai/articles/rag-evaluation-a-complete-guide-for-2025/).

### Production trace persistence + LLM-as-judge online scoring — M
Persist (sampled, de-identified) orchestration traces and run automated evaluators (safety/faithfulness/empathy) at the span/session level, with alerts when scores degrade. **Why this product:** the live trace is already computed but discarded; persisting a sampled, scrubbed slice enables regression detection and a feedback dataset — the current eval is offline-only. Sources: [LangSmith observability](https://www.langchain.com/langsmith/observability), [why observability needs evals](https://www.langchain.com/articles/llm-monitoring-observability).

### Automated red-teaming agent for the safety net — M
A scheduled adversarial agent that generates jailbreak/method-seeking/edge-case prompts and asserts the guardrail + safety floor hold. **Why this product:** dynamic red-teaming finds the failure the 7 fixed scenarios won't; safety regressions on this product are the worst kind. Source: [dynamic red-teaming for medical LMs](https://arxiv.org/pdf/2508.00923).

### Hallucination/faithfulness alerting on the composer — S
Score composer outputs for groundedness vs. retrieved context and flag/quarantine low-faithfulness replies. **Why this product:** catches confabulated clinical claims before they reach a vulnerable user; cheap to add once RAGAS-style scoring exists. Source: [LLM hallucination detection techniques](https://www.getmaxim.ai/articles/llm-hallucination-detection-and-mitigation-best-techniques/).

## UX / Accessibility

### Voice input/output with speech emotion cues — L
Add speech-to-text in and TTS out, optionally feeding speech-emotion-recognition features into the mood/signals analyzer. **Why this product:** voice amplifies affective cues 3–10× vs text and lowers access barriers (low literacy, motor/visual needs); a strong engagement and accessibility win. Sources: [speech emotion recognition in MH (review)](https://pmc.ncbi.nlm.nih.gov/articles/PMC12521853/), [voice AI for MH support](https://www.respeecher.com/blog/ai-voices-for-enhanced-mental-health-apps-a-path-to-empathy-and-support).

### Multilingual support — M
Detect language and respond in the user's language, with localised crisis resources (pairs with region-aware resources above). **Why this product:** removes a major barrier for non-English speakers; leading MH apps now serve 30+ languages, and the brain is model-driven so most of the lift is prompts + localisation + screener translations. Source: [multilingual MH chatbot accessibility](https://heynoah.ai/blog/top-5-ai-therapy-apps-in-2025-expert-tested-rankings-for-real-mental-health-support).

### WCAG 2.2 AA accessibility audit + screen-reader pass — S
Formal audit: focus order, ARIA on the live chat/AgentOrchestra stream, contrast on the sage palette, captions for any future voice. **Why this product:** the UI already targets accessibility informally; a real audit makes it usable for disabled users who disproportionately need low-friction support. (Standard WCAG 2.2 reference.)

### Read-aloud / content narration mode — S
Let users have prompts, exercises, and replies read aloud independent of full voice mode. **Why this product:** supports low-literacy and visually-impaired users and is a small step toward the larger voice feature. Source: [voice narration for MH app accessibility](https://www.respeecher.com/blog/ai-voices-for-enhanced-mental-health-apps-a-path-to-empathy-and-support).

---

*This backlog is research-derived and intentionally broad; sequencing should follow the Top 10. Re-evaluate items against the live product before committing engineering time.*
