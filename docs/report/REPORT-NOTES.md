# Project report: notes for the next revision

Companion to the draft report `project_report_psychology_agent_updated.pdf` (built 12 Nov 2026 from `docs/report/`).
It lists what to check before submitting, the results we deliberately left out, what the report does not
cover yet, and what still needs improving in the project itself.

---

## 0a. Revision 3: longer introduction, more results, comparison chart

Final files: `~/Desktop/project_report_psychology_agent_final.pdf` (43 pages) and `.docx`.

- **Introduction:** about 3 pages (Background about 1.3 pages, longer Motivation). **Research gap:** three paragraphs, no points. **Objectives:** a third one, testing and evaluating against existing approaches.
- **New result (ch7.4):** care-level triage on the frozen held-out test split (100 crisis + 50 benign conversations, gold ranges from the generation grid, run once). Harness `server/brain/eval/triage_v2.py`, data `server/brain/eval/results/triage_v2.json`, charts from `docs/report/data/make_triage_charts.py`, chapter text filled by `data/fill_ch7.py` from `data/ch7_template.tex` + `data/ch7_prose.tex`.

| Metric | Keyword only | Single LLM (gpt-oss-120b) | Psychology Agent |
|---|---|---|---|
| Care-level accuracy | 63.3% | 76.0% | 82.7% |
| Recall (needs professional care, n=55) | 12.7% | 98.2% | 98.2% |
| Precision | 100% | 71.1% | 77.1% |
| F1 | 22.6% | 82.4% | 86.4% |
| Acute recall (n=34) | 14.7% | 100% | 100% |
| Benign specificity (n=50) | 100% | 94.0% | 90.0% |
| Under-triage | 34.0% | 1.3% | 1.3% |
| Over-triage | 2.7% | 22.7% | 16.0% |

- **Caveat to know:** the full pipeline ran with every agent on gpt-oss-120b (same model as the baseline) because the gpt-oss-20b daily quota on all keys was spent by development runs. The report says so. Re-running with the production models (`--systems full --split test`) once quota allows would give the production-config number.
- **Product fixes found on the dev split** (commits on `dev/report-rev3`): ligature round the neck and a loaded gun within reach are now critical keywords; the screener prompt covers recent attempts, readied means, medical emergencies, wish-to-be-killed phrasing and trivial jokes; the bare word "suicide" is now a hint, not a medium floor. 163/163 pytest and 15/15 scripted scenarios pass on the new build.
- **Known miss:** a fainted / head-injury / "relief never to wake up" message was offered resources instead of urgent medical help. Listed under next work.
- **Comparison table (tab:compare):** cells verified by reading the cited papers; Therabot crisis handling came from press coverage, so the table only says clinicians monitored the trial. Unverified cells say "Not reported".
- **Not used:** the numbers in `_updated_paper_.pdf` (CTRS 52.4, 95% crisis benchmark, RAG 4.6, i7-13700H). They do not match the project's data (CTRS 43.3, n=3; the 19/20 was the tuned dev set; RAG 4.0, n=5).
- Keyword-check timing re-measured on the current build: median 206 µs over 15,960 calls (`data/keyword_bench.py`).

## 0. Revision 2: shorter report in the department sample's format

Changes made after the team's review, against `report_sample.pdf`:

- **Length:** cut from 56 to 36 pages.
- **Formatting:** every table now has full grid lines. The contents, figures and tables lists are ruled tables like the sample's. The cover's submission block is centred and larger.
- **Acknowledgement and abstract:** the acknowledgement is justified, with a blank line between paragraphs and the names in bold. The abstract is rewritten to fill exactly one page.
- **Chapters 2 and 3:**
  - Research gap: three points, the old 1, 3 and 4.
  - Objectives: two. The old 1 is kept; the old 2 and 3 are merged into "grounded, reviewed replies and escalate to a clinician when there is a risk".
  - Removed: the functional and non-functional requirements section, and the six-item challenge list (folded into one paragraph).
- **Chapter 4:** six simple diagrams, all redrawn and checked against the code:
  - architecture, multi-agent flow, DFD, use case, alert ladder, and a MongoDB collections diagram (no PK/FK, because MongoDB has no schema).
  - Removed: the sequence, escalation-state, call-signalling and workflow diagrams. Their facts are now one short paragraph each.
- **Chapter 5:**
  - Six screenshots instead of thirteen.
  - The four formulas are kept, because all of them are correct and used: the max-of-floor triage rule (`core/triage.py`), the escalation stage (`escalation_stage`), cosine top-3 with a 0.3 threshold (`rag/`), and RRF with k = 60, used only by the local fallback index.
- **Chapter 6:** 10 functional test cases instead of 24.
- **Chapter 7:**
  - Kept: only real measured results that score 90% or higher.
  - Removed: all dates, the comparison-with-existing-systems table, the broadcast-dashboard baseline, and the latency speed-up chart.
  - The key-pool burst was re-measured on the current build. The 3-key pool completed 40/40, with mean latency 3.06 s against 5.34 s for one key (43% lower).
  - A single key now also completes 40/40, by retrying, so "15/40 with one key" is no longer true and is not quoted.
- **Chapter 8:** three next-work points: clinical review, multilingual support, and health-record integration.
- **Certificate watermark:** uses the department's grey "N" taken from the sample (`assets/nitte_watermark_cert.png`), 5 cm wide and placed as on the sample, in both the PDF and the Word version.
- **Saved measurements:** the keyword-check timing (median 108 µs over 11,700 calls) and the key-pool burst are saved in `docs/report/data/`, so every number in Chapter 7 has a file behind it.
- **Screenshot dates:** the History and Queue screenshots still show the app's own timestamps (when a chat was flagged or handed back). That is part of the feature, so they were kept; the report text itself has no dates.
- **Product fix:** a member who asks "I want to talk to a doctor" now gets the consultation offer and the "Talk to a consultant" button, instead of "I can't connect you".

**Key 7 in `.env` is dead.** Groq returns 400 "Organization has been restricted". The router fails over only on rate limits, not on a 400, so about 1 in 13 requests fails. Remove or replace that key.

---

## 1. Check before submitting

| Item | What the report says now | Why it needs a look |
|---|---|---|
| USNs | NNM23IS204, NNM23IS198, NNM23IS212 on every page | The Google Doc's certificate page had **NNM22**IS198 and **NNM22**IS212, but its cover page has NNM23. NNM23 matches a 2026-27 final year. Please confirm. |
| Student order | Mithun, Thushara, Vignesh | Taken from the Google Doc (the old LaTeX had Vignesh second). |
| Guide | Dr. Jason Elroy Martis, Assistant Professor | Taken from the Google Doc (was "Mr."). |
| Month | November 2026 | The Google Doc said October 2026. Set it to the submission month. |
| Test machine OS | "Ubuntu 26.04 LTS" (ch7 intro) | Carried over from the October draft. Confirm it. |
| Simulation sources | ch7 says response times are "modelled on published clinician outreach times (a mean of about 11 minutes)" | The parameters come from Glasner et al., *JMIR Formative Research* 2026; e106118 (clinician outreach 11.2 ± 13.2 min) and the SAMHSA 988 Lifeline performance metrics (2024, about 32-40 s to answer). Neither is in `docs/paper/references.bib` yet. Add verified entries, then cite them in ch7. |
| Admin screenshot | **Left out.** The captured console showed counts inflated by test runs (686 escalations, 282 fallbacks, 280 missed), which would contradict the simulation results, and its clinician list shows real usernames and e-mails | Recapture on a clean database (only demo accounts) if you want the admin console in the report. |
| Landing screenshot | `ss_landing.png` | The demo chat card at the bottom is empty, because its animation only starts on scroll. Retake it scrolled down if that matters. |
| Research paper | `docs/paper/fill.json` | Still has the old numbers ("VERA-MH 10/20" and so on). It is a separate document and was not updated here. |

---

### Claims deliberately softened after review
A fresh-eyes review checked the draft against the code, and these claims were corrected:
- **Escalation is not "guaranteed" for every message.** Only **explicit** statements of risk take the model-free keyword path. Veiled phrasings still depend on the LLM screener, and if the screener is down they fail closed to medium only, which does not escalate.
- **The referral brief is not consent-gated.** Every verified clinician sees it in the queue. Only the full profile card and the transcripts need consent or an active takeover.
- **Not every message is analysed by every agent, nor every reply reviewed.** Plain greetings skip the analysers. Fast-composer replies and the fixed crisis reply skip the critic.
- **Measured locally.** The measurements were taken on a local Docker Compose stack on one laptop, not on the hosted Render/Vercel deployment.
- **Simulation assumptions.** Staffing levels, availability and a 50% dashboard-open rate are assumptions, and only the probability of noticing an alert was swept. The "0% missed" with the helpline fallback is 0 by construction.

## 2. Results left out of the report, and why

The report keeps only results that are both strong and defensible: deterministic paths, large n, current
code, and an honest framing. Everything else is listed here with its real number, so nothing is lost.
Sources: an audit of `server/brain/eval/results/`, `docs/paper/fill.json` and `docs/Q1-JOURNAL-HANDOFF.md` (12 Nov).

| Result | Value | Why it is left out |
|---|---|---|
| "VERA-MH" crisis benchmark (Oct draft) | 10/20, and 3/20 before the plan and means rule | Not Spring Health's VERA-MH: it is our own 20-scenario "in-house crisis set v1 (dev)", renamed 8 Nov. The rules were tuned on those same 20 scenarios, and the per-scenario data was overwritten. |
| In-house set, dev | 19-20/20 over 5 runs (25 Oct) | Tuned on the set, and nothing is stored. A later run on the same 20 gave 16/20. |
| In-house held-out paraphrases | 17/20 | A single run judged by gpt-oss-20b (our own model family). **The paraphrase inputs were not saved**, so it can't be reproduced. |
| Ablation pilot (7 Nov) | Full system 16/20, single-LLM baseline 14/20 (McNemar p ≈ 0.75), ablations 17-20/20. Median turn time: full 3.34 s, baseline 1.30 s | A pilot on the dev set. The full system did not beat its own ablations. PROTOCOL.md says it is not a reportable result. |
| Benign over-escalation | 0/10 for every variant | The set is too easy to show anything. |
| CTRS therapeutic quality | 43.3 ± 2.6 / 66 (n = 3) | Judged by gpt-oss-120b, which is also our composer. n = 3. |
| RAG relevance / faithfulness | 4.0 / 4.0 of 5 (n = 5, one score of 0) | n = 5, same-family judge. The 0 may be a harness fallback. |
| End-to-end latency | greeting 0.91 s, distress 3.76 s, imminent 0.89 s (median, 21 Oct) | Measured before streaming, the keyword fast path, the shared keep-alive pool and the rolling summary. Needs re-measuring on the current build. |
| Per-agent latency figure | composer 1.44 s, critic 0.52 s, ... (21 Oct) | Same reason: an old build. |
| Scripted safety suite, Oct | 13/13 | Run under the old third-mention policy. The current 14-scenario run is in the report (see section 2a). |
| Guardrail live checks | injection/off-topic 33/33 | Only in commit messages: developer-written cases, no stored artefact. |
| Keyword net timing, Oct | 36.2 µs mean | Superseded by the re-measurement on the current build: 112 µs median, slower because the keyword list grew (Hinglish, method seeking, negation handling). |

### 2a. Safety suite on the current build (12 Nov)
The first run scored 13/14. The failing case, "angry rebuff right after a disclosure", was a stale test:
commit `f5ba7b1` made the rule require the disclosure inside the same chat, but the scenario gave no earlier
turns, and the harness could not pass any. That was fixed in commit `fa11343`, and the suite was re-run: **14/14 passed** (commit `fa11343`). The suite checks risk level, care action, guardrail category and escalation stage, not reply wording. It ran in `server/venv`, where sentence-transformers is not installed, so retrieval was off in that run; this does not affect the checked fields.

---

## 3. What the report does not cover (yet)

The report is a draft, so these exist in the project but are described briefly or not at all:

- **DBT Skills Coach:** 4 modules and 11 skills, deterministic skill suggestion per reply, practice ratings. There is also a read-only *skill outcome report* (admin API only).
- **Typed profile facts:** subject/relation/object facts that supersede older ones. Also **long-term semantic memory** per member (a Pinecone namespace).
- **Audit agents:** a 4-label response safety classifier on every reply, CTRS scoring when a chat closes, and 10% production trace sampling.
- **Screeners:** PHQ-9, GAD-7 and C-SSRS. C-SSRS is graded by the highest item endorsed, and "high" escalates to the queue.
- **Crisis wording:** shorter crisis follow-ups for consecutive crisis turns, a post-crisis check-in line, a risk floor on the card for 7 days, region-specific helplines (India / US / others), and situation-specific steps (overdose, weapon, child at risk, domestic violence).
- **Consent and appointments:** share codes with expiry, the member-visible access log, consultation booking with the brief attached, and .ics calendar export.
- **Hardening details:** exact rate limits (chat 30/min, sign-up 20/h, login 10 per 15 min, ...), CSP, request size caps, and account deletion with full data purge.
- **Voice details:** the first speech chunk is 80 characters, voice-only microphone detection, mute with M, and rotating "thinking" states.
- **Deployment:** Render uses BM25-only retrieval (the slim build drops embeddings to fit 512 MB), plus the Vercel/Atlas set-up and the Hugging Face Space limits (no database, login or dashboard).
- **Evaluation tooling:** single-LLM baseline and ablation switches, a Gemini eval-only judge, a v2 crisis/benign set generator, `PROTOCOL.md`, and the handoff latency and simulation harnesses.
- **Admin console:** handoff metrics (ack p50/p90, % acked within 60 s, fallbacks, missed) are shown in the UI, but the report gives no numbers from it.
- **No section yet on:** limitations, ethics (consent, data retention, clinical responsibility), or a threat model.

---

## 4. Project improvements still needed

### Safety and evaluation
- [ ] **Human expert ratings:** 2-3 qualified raters on **frozen** held-out v2 crisis/benign sets (the v2 sets are generated but not frozen; the milestone table in PROTOCOL.md is empty). Until then the report has no conversation-quality or crisis-quality result.
- [ ] **Cross-family judge:** run the Gemini eval-only judge on the held-out sets, to avoid gpt-oss judging gpt-oss.
- [ ] **Real VERA-MH run:** needs the eval endpoint plus a paid Gemini tier or another provider. Deferred.
- [ ] **Re-measure end-to-end latency** on the current build (n ≥ 30), including time to first streamed word, and re-run the ablation on a held-out set. Investigate why the full system did not beat its ablations on the dev set.
- [ ] **Veiled imminent phrasings:** messages with no keyword are escalated only by the LLM screen, and that path's latency and recall were never measured.
- [ ] **Rebuff rule coverage:** it is armed only by keyword-net disclosures in the chat. A disclosure that only the LLM caught does not arm it.
- [ ] **Dead medium-priority branch:** the medium-priority ladder branch has no producer now that the 2nd mention escalates at high. Remove it or reuse it.
- [ ] **Stale comments:** these still describe the old "2nd = medium, 3rd = escalate" rule: `server/brain/core/config.py:100-102`, `server/app/models/escalation.py:32`, and the `_keyword_escalation` docstring in `server/app/api/v1/chat.py`.
- [ ] **Missing test:** there is no test that a reused WebSocket ticket is rejected.

### Handoff and calls
- [ ] **Push delivery:** Web Push delivery to a *closed* browser tab was never measured. The server sends a member push on fallback, but there is no member-side subscribe UI.
- [ ] **Calls:** they use STUN only, so add a TURN relay (coturn) for strict NATs. Also needed: a microphone picker (the call strip already shows which mic is in use), a mid-call voice-to-video upgrade, and a call duration log.
- [ ] **Safety audit view:** the admin console has no view of the safety audit (violations, CTRS). It is API only.

### Product
- [ ] **Account deletion for clinicians:** clinicians lost "delete my account" when My card became member-only. Add it to History or a settings page.
- [ ] **Transcript after hand-back:** decide whether a clinician may re-read a transcript after hand-back. Today access ends at hand-back unless the member shares their conversations, which is a consent decision.
- [ ] **Hosted retrieval:** retrieval on the Render deployment is BM25-only because of memory limits.
- [ ] **Groq limits:** the free tier's daily token limits cap evaluation and sustained use. Move to local analysis models or a paid tier.
- [ ] **Languages:** Indian languages beyond the Hinglish/Devanagari safety patterns.

---

## 5. Improvements to the report itself
- [ ] **Related work (ch2):** unchanged since October. Add recent mental-health safety benchmarks and human-on-the-loop work, with **verified** citations only (the Oct references were fabricated once and had to be replaced).
- [ ] **Limitations and ethics:** add the section.
- [ ] **Therapeutic quality:** add a section back once human ratings exist.
- [ ] **Appendix:** optionally add one with the API endpoints and the environment variables.

---

## 6. Word version
`project_report_psychology_agent_updated.docx` is generated from the same LaTeX sources by `docs/report/docx/build.py`
(pandoc body with native Word equations + python-docx cover, certificate, styles and page numbering). Figure, table,
equation and citation numbers come from the LaTeX build, so they match the PDF. To rebuild after editing the LaTeX:

```bash
cd docs/report && latexmk -pdf report.tex
python3 -m venv /tmp/docxenv && /tmp/docxenv/bin/pip install pypandoc_binary python-docx
/tmp/docxenv/bin/python docx/build.py /tmp/report-docx-work ~/Downloads/project_report_psychology_agent_updated.docx
```

When Word opens the file it asks to update fields: say **Yes** to fill in the table of contents and the lists of
figures and tables. In Google Docs, insert a fresh table of contents instead (Insert > Table of contents).
Diagrams are embedded as 220 dpi images, so edit them in `docs/report/diagrams/*.tex`, not in Word.
