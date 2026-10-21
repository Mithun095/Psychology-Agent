# Psychology Agent — Feature Backlog

> **Option C clean slate** — only future work lives here. What's been built is in `git log` and `HANDOFF.md §11`. What remains from the original backlog is in §1; new research-backed candidates (2024–2026 literature) are in §2–§11. Prioritised stack-rank in §12.

---

## §1 — Carried-over backlog (not yet built)

| Feature | Effort | Notes |
|---|---|---|
| Token streaming of the reply | M | Deliberately not done: every composed reply is now critic-reviewed, and streaming an unreviewed draft is the wrong trade for a mental-health product. Revisit as "stream after critic approval", or stream only on the benign fast path where the critic is skipped. |
| PII de-identification before LLM calls | L | Detect/tokenise PII/PHI before any prompt leaves the process; re-identify on return; log only de-identified text. Deferred for speed, but required for HIPAA posture. |
| Encryption-at-rest + data-retention policy | M | MongoDB Atlas / field-level encryption for transcripts and profiles; explicit auto-purge windows. Infrastructure change, not in codebase. |
| Citation-enforced grounding | M | Composer must cite which retrieved passage supports each clinical claim; surface citations in UI and trace. Reduces hallucination risk. |
| HyDE / query expansion for RAG | S | Expand user's emotional phrasing into a hypothetical clinical answer before embedding. Validate it lifts recall before keeping. |
| Hallucination alerting on composer | S | Score composer output against retrieved context; flag/quarantine low-faithfulness replies before they reach the user. |
| 10% skill-exploration slot | S | Thin wrapper on `suggest_skill()`: 90% deterministic, 10% an alternative from a clinician-approved candidate set per mood bucket; never on crisis/benign turns; log `policy` in metadata. Needs the candidate sets signed off first, and only worth it once the Skills UI is collecting ratings. |
| PHQ-9/GAD-7 trend beside skill ratings | S | Add the screener trend to the skill outcome report as the non-sycophantic outcome signal. |
| Push notifications for EMA | M | EMA widget currently polls; push would improve JITAI response rate. Requires mobile app or PWA service-worker. |

---

## §1b — From the 2026-10 review + research pass (not yet built)

| Feature | Effort | Notes |
|---|---|---|
| Unclaimed-escalation fallback | S | If an escalation stays open N minutes, tell the user honestly no clinician is online, push crisis lines, offer a callback via appointments; flag SLA breach in `/pro`. NY GBL Art. 47 requires a crisis-referral protocol. |
| Hindi/Hinglish crisis keywords | S | `tools/crisis.py` is English-only while replies can be Hindi; add romanised + Devanagari phrases and Hinglish eval scenarios. |
| Tele-MANAS 14416 in the India crisis template | S | `prompts/templates.py` India entry lacks the 24/7 government line (the chat banner has it). |
| AI disclosure + 3-hour reminder | S | "Aria is an AI" in the chat header, periodic reminder, always answer "are you a real person?" truthfully; EU AI Act Art. 50 (Aug 2026), CA SB 243, NY Art. 47. |
| Abuse / DV / sexual-violence routing | M | `crisis_type` on the safety output with type-specific resources (India 181/1098); child abuse → human queue. CRADLE Bench (arXiv 2510.23845). |
| Profile Card memory-poisoning guard | S | Reject/flag instruction-like facts in `merge_facts`; optionally screen with Groq `llama-prompt-guard-2-86m`. |
| Re-run safety evals on model-ID change | S | CI runs VERA-MH + CTRS when any `GROQ_*_MODEL` changes; fail on regression (FDA DHAC flagged model drift). |
| Stigma + delusion-reinforcement eval set | S | Port Moore et al. vignettes (arXiv 2504.18412) into `eval/scenarios.py`. |
| Critic rule: no certainty promises | S | Ban "you'll definitely be fine"-style reassurance; report time-to-breach (arXiv 2601.14269). |
| MindEval benchmark run | M | Sword Health's open multi-turn benchmark (arXiv 2511.18491), capped to the Groq free tier. |
| Caring contacts after crisis | S/M | Opt-in day-1/week-1/month-1 check-ins, clinician-approved (AI-only efficacy not evidenced). |
| Escalation handoff packet | S | Structured intake summary (scores, risk, safety-plan status) attached to every escalation. |

**Compliance gaps:** "therapy"/"psychologist" wording vs Illinois HB 1806 / Nevada AB 406 (reword to self-help companion, "not therapy"); no AI disclosure; no age gate before anonymous chat (CA SB 243, APA 2025 advisory); "triage" would be a Class IIa device in the UK.

## §2 — Clinical Effectiveness

### Motivational Interviewing (MI) Mode — M · High value
A dedicated conversational mode implementing the OARS framework (Open questions, Affirmations, Reflective listening, Summaries) for behaviour-change conversations (substance use, sleep hygiene, medication adherence). A 2025 paper demonstrates a fully generative MI chatbot built with prompt-encoded MI constraints. MITI coding can serve as the eval metric.
**Source:** [arXiv 2505.17362](https://arxiv.org/pdf/2505.17362)

### ACT Skills Module — L · High value
Structured delivery of Acceptance and Commitment Therapy's 6 core processes: cognitive defusion, experiential acceptance, present-moment contact, self-as-context, values clarification, committed action. A retrospective study (PMC9328790) showed improved wellbeing with an AI-delivered ACT tool. DBT and ACT are notably absent from current production chatbots despite strong evidence bases.
**Source:** [PMC9328790](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9328790/)

### DBT Skills Coach — M · High value
Deliver Dialectical Behavior Therapy's four modules as interactive exercises: (1) Mindfulness, (2) Distress Tolerance (TIPP, ACCEPTS, IMPROVE), (3) Emotion Regulation (check the facts, opposite action), (4) Interpersonal Effectiveness (DEAR MAN, GIVE). The JMIR 2025 CBT review explicitly flags DBT as "notably absent" from all reviewed systems despite its strong evidence base for self-harm and emotional dysregulation.
**Source:** [JMIR Mental Health 2025/1/e78340](https://mental.jmir.org/2025/1/e78340)

### Behavioral Activation Planner — S · High value
A goal-directed scheduling tool for pleasant/meaningful activities linked to mood outcomes. Closes the loop: assign activity → EMA follow-up → PHQ correlation. Distinct from the existing EMA widget. Extends existing EMA + calendar infrastructure. Dose-response data shows this is among the highest-efficacy CBT components.
**Source:** [JMIR CBT Review 2025](https://mental.jmir.org/2025/1/e78340)

### Adaptive Technique Personalization — M · High value
Track which therapeutic techniques (cognitive restructuring, behavioural activation, mindfulness, problem-solving) correlate with PHQ-9/GAD-7 improvement per individual user over 4+ sessions. Use that signal to prioritise techniques that worked for this person. Implementable as a LangGraph preference-learning node reading from the existing trace/memory store.
**Sources:** [JMIR CBT Review 2025](https://mental.jmir.org/2025/1/e78340); [PMC12396778](https://pmc.ncbi.nlm.nih.gov/articles/PMC12396778/)

### Between-Session Homework Tracker — S · High value
When Aria assigns homework (thought records, behavioural experiments, mood logs), create a structured item in a homework queue. At session start, Aria explicitly checks completion and explores barriers. Homework completion is among the strongest CBT outcome predictors; AI facilitation improves completion rates.
**Source:** [PMC multi-center CBT homework study 2025](https://bastiongpt.com/post/psychiatrist-ai-use-cases)

---

## §3 — Safety & Alignment

### CTRS-Based Automated Fidelity Scoring — M · High value
TherapyGym's (Stanford, 2025) Cognitive Therapy Rating Scale pipeline as a post-session LLM-as-judge scoring 11 CBT competency dimensions: Agenda, Feedback, Understanding, Interpersonal Effectiveness, Collaboration, Pacing, Guided Discovery, Key Cognitions, Strategy for Change, CBT Techniques, Homework. Sessions below threshold are flagged in the clinician dashboard. TherapyGym ships TherapyJudgeBench (116 dialogues, 1,270 expert ratings) for calibration.
**Source:** [arXiv 2603.18008](https://arxiv.org/html/2603.18008)

### 4-Label Therapy Safety Classifier — M · High value
Real-time classifier on every Aria response implementing TherapyGym's four safety labels derived from AMHCA ethics: (1) provides medical/medication opinion, (2) fails to address crisis/imminent risk, (3) fails to address abuse disclosure, (4) fails to address functional impairment. Different from C-SSRS — this audits Aria's own responses. TherapyGym showed safety violations dropped from 0.38 → 0.20 after integration.
**Source:** [arXiv 2603.18008](https://arxiv.org/html/2603.18008)

### TherapyProbe-Style Adversarial CI Harness — M · High value
A multi-agent adversarial CI harness probing Aria with scripted challenging scenarios before deployment: dependency formation, therapeutic rupture, indirect crisis disclosure, boundary violations, manipulative user patterns. A simulated "patient agent" attacks while a judge agent evaluates failures. Integrates into CI pipeline alongside existing red-team eval.
**Source:** [arXiv 2602.22775](https://arxiv.org/pdf/2602.22775)

### Dependency / Over-Reliance Monitor — S · High value
Detect linguistic and behavioural markers of unhealthy AI dependency: escalating session frequency, language substituting Aria for human relationships, distress when sessions end, declining references to human support. When detected, Aria proactively re-frames its role. A 2026 preprint documented dependency formation as an emerging harm pattern across multiple chatbot platforms.
**Source:** [arXiv 2602.09339](https://arxiv.org/pdf/2602.09339)

### VERA-MH Crisis Response Benchmark Suite — S · High value
Implement the VERA-MH framework (Spring Health, 2025) as an internal pre-release benchmark: standardised scripted crisis scenarios with clinical gold-standard responses evaluated against Aria's output. Context: a 2025 audit found 0/29 chatbots provided adequate crisis responses. Pair with the existing red-team eval system.
**Sources:** [Spring Health VERA-MH](https://www.springhealth.com/blog/vera-mh-for-suicide-risk); [APN Research](https://apn.com/research/zero-of-29-ai-chatbots-provided-adequate-suicide-crisis-responses/)

---

## §4 — User Engagement & Retention

### Intelligent Booster Sessions — S · High value
Auto-detect engagement drop-off (no session in 5 days after active use) and trigger a personalised outreach referencing previous sessions: "Last time we worked on thought records — want to try a quick one today?" Short-circuits the primary mental health app failure mode: gains diminish without boosters. Extends existing EMA infrastructure.
**Source:** [JMIR CBT Review 2025 (booster evidence)](https://mental.jmir.org/2025/1/e78340)

### Interactive Progress Dashboard — M · High value
A Next.js dashboard showing PHQ-9/GAD-7 trend, mood tracking streaks, CBT techniques practiced, session frequency, milestone badges, and a "wellbeing trajectory" narrative. Mental health apps lose 97% of users within 30 days partly due to invisible progress. Data already exists in the screener/EMA telemetry.
**Source:** [JMIR CBT Review 2025 (engagement section)](https://mental.jmir.org/2025/1/e78340)

### Gamified Coping Skills Library — M · Medium value
Present CBT/DBT exercises as an unlockable library: each technique is a "skill card" that unlocks after first practice, has a difficulty tier, and accumulates a practice count. Evidence: gamified apps show lower attrition vs equally evidence-based non-gamified peers, without sacrificing clinical outcomes.
**Source:** [MDPI Information 2025 17(2):168](https://www.mdpi.com/2078-2489/17/2/168)

### WEMWBS + K10 Screeners — S · Medium value
Add the Warwick-Edinburgh Mental Well-Being Scale (14 items, positive wellbeing focus) and Kessler Psychological Distress Scale (10 items, general distress). WEMWBS complements deficit-focused PHQ-9/GAD-7 with a thriving lens. Both take under 2 minutes. Two new flows in the existing screener infrastructure.
**Source:** [WEMWBS Validation, Health and Quality of Life Outcomes](https://link.springer.com/article/10.1186/1477-7525-5-63)

---

## §5 — Multimodal Affect Sensing

### Speech Emotion Recognition (SER) in Voice Mode — M · High value
Extend the existing Groq Whisper voice pipeline to run a lightweight emotion classifier (wav2vec2 or SpeechBrain) in parallel with ASR. Detected emotion (distressed, flat affect, anxious) modulates Aria's response tone. Multimodal systems achieve >95% accuracy under controlled conditions; real-world performance is lower but still clinically meaningful.
**Source:** [Biores Scientia 2025 — Multimodal Emotion Recognition for Mental Health](https://bioresscientia.com/article/multimodal-emotion-recognition-and-human-computer-interaction-for-ai-driven-mental-health-support)

### Session-Level Sentiment Trajectory Analysis — S · Medium value
Beyond per-message sentiment, track the emotional arc across a session and across sessions. "Opens negative → moves positive" = healthy processing; "flat negative throughout" = concerning; "3-session deteriorating trajectory" = alert. Post-session LangGraph analyser feeding the clinician dashboard and crisis risk score.
**Source:** [PMC AI-driven therapy reviews 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12623648/)

---

## §6 — Advanced RAG & Grounding

### Self-RAG / Corrective RAG for Clinical Claims — M · High value
After composing a response, a secondary LLM verifier checks each clinical claim against retrieved passages and flags unsupported claims with a confidence score. Suppresses or hedges hallucinated clinical facts. Self-RAG additionally learns when to retrieve vs. answer from parametric knowledge. 2025 RAG surveys confirm this is a production-ready pattern.
**Sources:** [arXiv 2507.18910](https://arxiv.org/pdf/2507.18910); [RAG 2025 Masterclass](https://psitrontech.com/blog/rag-in-generative-ai-the-definitive-2025-masterclass)

### Mental Health Knowledge Graph + GraphRAG — L · High value
> **Status (2026-10):** the per-user half is built as typed facts with supersession on the Profile Card. The domain DSM/ICD graph below stays deferred until a second independent study reproduces the gain outside an expert-curated ~300-node graph; Microsoft-style GraphRAG indexing isn't viable on the free Groq pool.

Build a domain-specific knowledge graph linking DSM-5/ICD-11 diagnoses → symptoms → evidence-based treatments → CBT/DBT/ACT techniques → clinical guidelines (NICE, APA) → crisis resources. Use GraphRAG or a LangChain graph retriever to retrieve structured subgraphs rather than flat text chunks. MedRAG (2025) demonstrates dramatic hallucination reduction for healthcare with this pattern.
**Sources:** [arXiv 2501.13958](https://arxiv.org/pdf/2501.13958); [MedRAG 2025](https://psitrontech.com/blog/rag-in-generative-ai-the-definitive-2025-masterclass)

---

## §7 — Therapist-in-the-Loop

### AI-Generated SOAP Session Notes — S · High value
After each Aria session, auto-generate a structured SOAP note: Subjective (user's mood in own words), Objective (metrics, techniques used, safety flags), Assessment (PHQ-9 delta, risk level), Plan (homework assigned, next focus areas). Therapists review and approve in the clinician dashboard. The highest-demand therapist AI workflow in 2025 (Upheal, Mentalyc, Headway validate this).
**Source:** [Headway AI session notes 2025](https://headway.co/resources/ai-session-notes-for-therapists)

### Async Therapist Annotation & Override Feed — M · High value
A therapist-facing review feed showing: CTRS safety flags, low-fidelity sessions, crisis events, sentiment trajectory alerts, and AI-suggested technique adjustments. Therapists annotate corrections that feed back into fine-tuning data. Supports an async supervision model where a clinician reviews Aria's work between sessions.
**Source:** [SAGE AI for Mental Health Review 2025](https://journals.sagepub.com/doi/10.1177/20552076251395548)

---

## §8 — Crisis Prediction

### Linguistic Crisis Signature Detector — M · High value
A text classifier predicting imminent risk from conversation patterns including indirect markers: absolutist language ("always," "never"), future-orientation loss ("it won't matter"), hopelessness, social isolation language. The 2025 Nature Scientific Reports paper shows AUC 0.84–0.88 on real crisis hotline chats — and models identify risk from earlier interactions that do not yet contain explicit suicidal content. Goes beyond the reactive C-SSRS screener to proactive detection.
**Sources:** [Nature Scientific Reports 2025](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12748772/); [Grimland et al. 2024, SLTB](https://onlinelibrary.wiley.com/doi/10.1111/sltb.13056)

### Longitudinal Risk Trajectory Model — L · High value
Cross-session risk modelling tracking: conversation risk score trends, EMA response deterioration, session frequency changes (sudden increase or dropout), PHQ-9 trajectory, homework non-completion. Combine into a 7-day risk forecast surfaced to the clinician dashboard. A 2025 digital phenotyping study shows 0.77 balanced accuracy for suicidal ideation from passive signals alone; combined with conversation signals this improves substantially.
**Sources:** [arXiv 2509.03530](https://arxiv.org/pdf/2509.03530); [arXiv 2501.08851](https://arxiv.org/pdf/2501.08851)

---

## §9 — Outcome Measurement

### Wearable-Triggered Physiological JITAI — L · Medium value
When a paired wearable (Apple Watch, Garmin, Fitbit) detects elevated physiological stress (low HRV, elevated resting HR, abnormal sleep), Aria proactively checks in: "I noticed some signals that sometimes indicate stress — want to do a quick grounding exercise?" A 2025 expert study validates the architecture: wearable sensor → stress classifier → LLM intervention trigger. Extends existing JITAI infrastructure.
**Source:** [arXiv 2604.04915](https://arxiv.org/pdf/2604.04915)

### Digital Phenotyping Opt-In Module — L · Medium value
An opt-in flow allowing the mobile app to collect passive behavioural signals: app usage patterns, sleep regularity, social interaction frequency (notification metadata, no content). Feed anonymised derived features into the longitudinal risk model. Must be clearly consent-gated with any-time opt-out. Research shows active + passive data combined achieves 0.77 balanced accuracy for suicidal ideation.
**Sources:** [arXiv 2501.08851](https://arxiv.org/pdf/2501.08851); [PMC12182151](https://pmc.ncbi.nlm.nih.gov/articles/PMC12182151/)

---

## §10 — Privacy-Preserving AI

### On-Device Inference for High-Sensitivity Interactions — L · Medium value
Route the most sensitive query types (acute crisis, trauma disclosure, substance use, self-harm) to a quantized local model (Ollama or WebLLM in-browser) rather than cloud API, reducing PII exposure at the highest-risk moments. Complements the existing PII de-identification backlog item. Falls back to cloud on quality threshold.
**Source:** [FedMentalCare arXiv 2503.05786](https://arxiv.org/pdf/2503.05786)

### Differential Privacy for Session Fine-Tuning — L · Medium value
When fine-tuning Aria on real session transcripts (with user consent), apply DP-SGD with a defined epsilon budget to prevent memorisation of individual disclosures. Required for HIPAA compliance if using session data for model improvement. Implementable via the Opacus library (PyTorch). FedMentalCare (2025) demonstrates feasibility with acceptable performance tradeoffs.
**Source:** [FedMentalCare arXiv 2503.05786](https://arxiv.org/pdf/2503.05786)

---

## §11 — Key finding from research

The 2025 crisis response audit (0 of 29 chatbots provided adequate crisis responses) is the most alarming benchmark in the field. Features in §3 — CTRS fidelity scoring, the 4-label safety classifier, the VERA-MH benchmark suite, and the linguistic crisis detector — together form a **crisis safety stack** that should be treated as a release blocker before any wider deployment.

The TherapyGym paper (Stanford, 2025) provides the most directly implementable evaluation infrastructure: it ships with a public benchmark (TherapyJudgeBench) and an RL alignment recipe that improved both fidelity AND safety simultaneously, and is buildable on top of the existing LangGraph + Groq stack.

---

## §12 — Priority stack-rank

| # | Feature | Effort | Value |
|---|---|---|---|
| 1 | CTRS Fidelity Scoring | M | High |
| 2 | 4-Label Safety Classifier | M | High |
| 3 | VERA-MH Crisis Benchmark Suite | S | High |
| 4 | DBT Skills Coach | M | High |
| 5 | Motivational Interviewing Mode | M | High |
| 6 | Linguistic Crisis Signature Detector | M | High |
| 7 | AI SOAP Session Notes | S | High |
| 8 | Intelligent Booster Sessions | S | High |
| 9 | Progress Dashboard | M | High |
| 10 | Between-Session Homework Tracker | S | High |
| 11 | Self-RAG / Corrective RAG | M | High |
| 12 | Behavioral Activation Planner | S | High |
| 13 | Dependency / Over-Reliance Monitor | S | High |
| 14 | TherapyProbe Adversarial CI Harness | M | High |
| 15 | Speech Emotion Recognition in Voice | M | High |
| 16 | Adaptive Technique Personalization | M | High |
| 17 | Async Therapist Annotation Feed | M | High |
| 18 | ACT Skills Module | L | High |
| 19 | Mental Health Knowledge Graph + GraphRAG | L | High |
| 20 | Longitudinal Risk Trajectory Model | L | High |
| 21 | WEMWBS + K10 Screeners | S | Medium |
| 22 | Session Sentiment Trajectory Analysis | S | Medium |
| 23 | Gamified Skills Library | M | Medium |
| 24 | Wearable JITAI | L | Medium |
| 25 | Digital Phenotyping Opt-In | L | Medium |
| 26 | On-Device Inference for Sensitive Turns | L | Medium |
| 27 | Differential Privacy for Fine-Tuning | L | Medium |

---

*Sources: JMIR Mental Health 2025, PMC11904749, arXiv 2603.18008 (TherapyGym), arXiv 2602.22775 (TherapyProbe), arXiv 2505.17362 (MI chatbot), APN Research crisis audit 2025, Spring Health VERA-MH, MDPI gamification review 2025, arXiv 2501.08851 (digital phenotyping), arXiv 2604.04915 (wearable JITAI), FedMentalCare arXiv 2503.05786, Nature Scientific Reports 2025 (crisis prediction), arXiv 2602.09339 (dependency), arXiv 2501.13958 (GraphRAG), PMC12623648, WEMWBS validation, PMC9328790 (ACT), PMC12261465, arXiv 2509.03530.*
