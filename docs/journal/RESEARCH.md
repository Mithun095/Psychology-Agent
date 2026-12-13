# Research notes for the JMIR Mental Health journal version

Compiled 2026-12-08. Each fact below comes from a page or PDF that was actually read, and its source is given.

- **[inferred]** marks my own reasoning.
- **[derived]** marks a number I computed from a primary source.
- All DOIs were resolved through the Crossref API (`api.crossref.org/works/<DOI>`), or through DataCite for Zenodo.
- All arXiv IDs were resolved through the arXiv API. The title, authors and year were checked against the paper in every case.

---

## 1. JMIR Mental Health author requirements

**Access note.** support.jmir.org returns HTTP 403 to fetchers. Its Knowledge Base (KB) articles were read through the site's public Zendesk API. The links below are the canonical article URLs.

### 1.1 Article type

Use **Original Paper**. Sources: the [article types KB](https://support.jmir.org/hc/en-us/articles/115004950787-What-are-the-article-types-for-JMIR-Publications-journals), updated 2026-10-15, and the [study-design subtitle KB](https://support.jmir.org/hc/en-us/articles/360032676471-What-are-some-examples-of-methods-study-designs-that-should-appear-in-the-article-title).

- An Original Paper "presents original research studies of various study designs." It must follow the IMRD order: Introduction, Methods, Results, Discussion.
- It has no hard word limit.
- "Studies that review or systematically analyze apps or websites are Original Papers."
- The other article types do not fit:
  - Research Letter: up to 1000 words, up to 10 references, up to 2 tables or figures.
  - Viewpoint: may not use Methods or Results headings.
  - "Short Paper" is **not** a current JMIR type.
- **Title subtitle.** JMIR lists study-design subtitles. The best fit is **"Algorithm Development and Validation"** [inferred]. Other options listed include "Development and Usability Study" and "Content Analysis".
- **Title rules** ([KB](https://support.jmir.org/hc/en-us/articles/115002943791-What-are-JMIR-s-guidelines-for-article-titles)):
  - at most 280 characters, in title case;
  - format "Issue/Intervention in Demographic/Condition: Method/Study Design";
  - must "not reveal the results";
  - no abbreviations except approved ones (AI is approved).

### 1.2 Abstract

- **Structured, at most 450 words.** The headings are Background, Objective, Methods, Results, Conclusions.
- A Trial Registration heading is needed only "if applicable". This is not a trial, so omit it.
- No references, citation numbers or hyperlinks in the abstract.
- Abbreviations defined in the abstract must be defined again in the main text.
- Results must give quantitative data, not P values alone.

Sources: [abstract guidelines KB](https://support.jmir.org/hc/en-us/articles/360020341552--for-authors-Guidelines-for-writing-abstracts) and the [submission guide](https://support.jmir.org/hc/en-us/articles/37982552280987-Submitting-Your-Manuscript-to-JMIR-Publications-A-Guide-for-Authors).

**Keywords.** The submission guide asks for 5–10 keywords separated by semicolons, preferably MeSH terms. The [keywords KB](https://support.jmir.org/hc/en-us/articles/360016786231-Choosing-Keywords) says 5–12, "typically about a dozen". **About 10 satisfies both.**

### 1.3 Main text order

This order is from the journal's [Instructions for Authors](https://mental.jmir.org/author-information/instructions-for-authors):

1. Title
2. Abstract
3. Keywords
4. Introduction
5. Methods. Must include an **"Ethical Considerations"** subsection (see 1.7).
6. Results. Its subheadings should mirror the Methods subheadings ("highly recommended").
7. Discussion
8. End matter (see 1.6)
9. Multimedia Appendices
10. References

**Discussion subheadings.** The submission guide gives "Principal Findings, Comparison With Prior Work, Limitations, Conclusions". The journal page says "Principal Results" instead of "Principal Findings". Use the submission-guide wording.

**Headings.** If a section has subheadings, it needs at least 2 of them, in title case ([headings KB](https://support.jmir.org/hc/en-us/articles/360017464552-How-should-headings-be-formatted)).

**Style and title page.**

- AMA Manual of Style, 11th edition, in US English.
- Author names, degrees, ORCIDs and affiliations go into the submission form, not into a title page. Every author must have an ORCID by the time of acceptance.
- A cover letter is required.

### 1.4 Length, figures and tables

**Length** ([KB](https://support.jmir.org/hc/en-us/articles/115002798327-Manuscript-Length-and-Word-Count-Guidelines)):

- There is no strict maximum, but **10,000 words is "strongly recommended"** for original research.
- The count includes the title, abstract, body, tables, captions, abbreviations, end statements and AI statement.
- It excludes figures, Multimedia Appendices and references.
- The submission guide says papers over 10,000 words incur extra fees. The fee page does not list such a fee.

**Figure and table counts** ([KB](https://support.jmir.org/hc/en-us/articles/360021623072-How-many-tables-and-figures-can-I-include-in-my-article)):

- Soft limit of **5 tables and 8 figures**. Extra items go into Multimedia Appendices.
- Tables must be real Word tables in portrait orientation. A table longer than about 3 pages goes to an appendix.

**Figure files** ([KB](https://support.jmir.org/hc/en-us/articles/115002199367)):

- **PNG only**, no transparency, at most 5 MB and at most 1200×1200 px.
- Upload each figure separately and also keep it in the manuscript.
- Captions must not start with "Figure 1".
- Do not rely on color alone to distinguish data.
- For web or mobile interventions, 1–2 screenshots are "usually required".

**Figure types that are not allowed** ([KB](https://support.jmir.org/hc/en-us/articles/360013033312)):

- simple pie charts;
- simple single-variable bar graphs, with or without error bars;
- word clouds;
- tables pasted as images.

Stacked or complex bar charts and node diagrams are allowed. **Check this against our current figures.**

### 1.5 References

Source: [references KB](https://support.jmir.org/hc/en-us/articles/115001333067).

**In-text citations.** Numbered in order of first appearance, in **square brackets**: [1], [1,3,18], [2-13].

**Reference list format.**

- Use a Word numbered list. AMA 11th edition is recommended. Article titles are in sentence case.
- End each journal reference with `doi:10.xxxx` or `PMID:nnnn`, without brackets.
- Every reference needs at least one identifier: a DOI or PMID, an ISBN, or a URL with its access date.

**Special cases.**

- A URL cited in the text becomes a numbered reference with an access date. Do not put hyperlinks in the text.
- Cite preprints like journal articles, with the full posting date.
- Software gets a web reference only if it is the subject of the paper.

**No reference cap** for Original Papers.

### 1.6 Required end statements

**The two JMIR sources give different orders.**

- The journal page: Acknowledgements → Funding → Conflicts of Interest → Data Availability → Author Contributions → Abbreviations → Multimedia Appendix → References.
- The KB headings, contributions and COI articles: Acknowledgments → Data Availability → Authors' Contributions → Conflicts of Interest → Abbreviations.

Follow the journal page; the editors will reorder if needed [inferred].

| Statement | Rule (source) |
|---|---|
| Acknowledgments | Optional. Must not contain contributions, COI or AI use ([KB](https://support.jmir.org/hc/en-us/articles/360015982471)) |
| **Funding** | Mandatory. The heading is exactly "Funding". If there was none: "The authors declared no financial support was received for this work." |
| **Conflicts of Interest** | Mandatory. If none: "None declared." **We must disclose that we built the system we evaluate.** JMIR: authors who "evaluate innovations and software … that they have created themselves … whether or not they have financial interests" must say so ([KB](https://support.jmir.org/hc/en-us/articles/115001252671)) |
| **Data Availability** | Required for original research, per the submission guide. Must also mention code: "If code was generated during the study, then this also should be included." ([data policy](https://support.jmir.org/hc/en-us/articles/360030832631)) |
| Authors' Contributions | CRediT roles, by author initials, e.g. "Conceptualization: AB (lead)". Do not write "all authors contributed equally" ([KB](https://support.jmir.org/hc/en-us/articles/115000525871)) |
| **Abbreviations** | Required. List, alphabetically, every abbreviation used 3 or more times in the abstract or body. AI, API, CI, SD and IQR need no expansion |
| **Generative AI disclosure** | Answered on the **submission form**. JMIR then generates its own end section. Do not disclose AI use in Acknowledgments. JMIR asks authors to "submit all generative AI conversations used in the preparation of the manuscript as a Multimedia Appendix" ([policy, updated 2026-10-23](https://support.jmir.org/hc/en-us/articles/13387268671771)). **This covers AI help with this journal conversion.** The LLMs inside our system are study materials. Report them in Methods with model IDs, not in this disclosure [inferred] |

### 1.7 Ethics for a study without human participants

**An Ethical Considerations subsection in Methods is mandatory.** JMIR requires it for "observations of public behaviors, or secondary data analyses". If no ethics review was sought, we must give the reason and cite the relevant institutional policy ([headings KB](https://support.jmir.org/hc/en-us/articles/360017464552-How-should-headings-be-formatted), [submission guide](https://support.jmir.org/hc/en-us/articles/37982552280987-Submitting-Your-Manuscript-to-JMIR-Publications-A-Guide-for-Authors)).

**For secondary data** ([IRB KB](https://support.jmir.org/hc/en-us/articles/360048970851)), we must:

1. state the ethics status of the original data collection;
2. justify, by citing the exact policy, why no new review was sought;
3. state that we had permission or a license to use the data. The Zenodo record is CC BY 4.0.

**Reddit data needs care.** JMIR says that for social-media posts we should "comment on the criteria proposed by Eysenbach & Till (BMJ 2001)". It also says IRB approval "is often particularly important for research with mental health e-communities" ([IRB KB](https://support.jmir.org/hc/en-us/articles/360048970851)).

The social-media KB is more relaxed. Large-scale text analysis is "generally not considered human subjects research". But "when in doubt … contact the IRB/REB … to get an exemption". A retrospective exemption is possible ([social media KB](https://support.jmir.org/hc/en-us/articles/115001620728)).

**Recommendation [inferred]:** get a written (retrospective) exemption from the institutional ethics board. Add a short Eysenbach–Till paragraph covering the de-identified, CC BY dataset and the fact that we quote no verbatim posts. State that the synthetic conversations involved no human participants and no human raters.

### 1.8 Multimedia Appendices

**Naming and citation** ([KB](https://support.jmir.org/hc/en-us/articles/115002199367), [upload KB](https://support.jmir.org/hc/en-us/articles/115003396688)):

- Cite them in the text as "Multimedia Appendix 1", numbered in order of first citation.
- Do not put the number in the file name or caption.
- Items inside an appendix are numbered "Figure S1" or "Table S1" and cited as "Table S1 in Multimedia Appendix 2".

**Files:**

- Use one file per appendix. Source code may be zipped into one appendix.
- PDF is recommended. Size limits are 255 MB, or 200 MB for video.

**Content rules:**

- Appendices are not copyedited.
- Each appendix needs its own reference list.
- **Reporting checklists always go in as a Multimedia Appendix.** So do AI prompts and conversations.

**Suggested appendices [inferred]:**

1. CHART checklist
2. Prompts and agent specifications
3. Synthetic test suite
4. Per-class confusion matrices
5. Generative-AI conversations

### 1.9 Reporting checklist

**What JMIR lists.** The [reporting guidelines KB](https://support.jmir.org/hc/en-us/articles/115001575267), updated 2026-10-15, lists:

- **Required:** CONSORT and CONSORT-EHEALTH, for RCTs only.
- **Recommended:** TRIPOD; CREMLS and JMIR's machine-learning guideline, both for ML prediction models.

It does **not** name CHART, TRIPOD-LLM, TRIPOD+AI, MI-CLEAR-LLM or DECIDE-AI. I found no JMIR editorial on reporting LLM or chatbot evaluations.

**Recommendation [inferred]:**

- **Primary checklist: CHART** (Chatbot Assessment Reporting Tool; 12 items and 39 subitems). Its items cover model identifiers, prompt engineering, query strategy, performance evaluation, sample size, ethics and data availability. These match an offline evaluation of an LLM chatbot.
- **Optional addition: TRIPOD-LLM.** It covers the classifier and triage component on the C-SSRS data.
- **Not applicable:**
  - CONSORT-EHEALTH: this is not an RCT.
  - DECIDE-AI: it is for early live clinical evaluation.
  - MI-CLEAR-LLM: it is a short accuracy-reporting list from radiology. It could be cited but is not needed.
- **Useful guide for choosing:** Huo et al. 2025 in *npj Digital Medicine* (BibTeX in Section 3). I did not read its full text.

### 1.10 Article processing fee

An APF of **US $3150** is payable on acceptance ([fee page](https://mental.jmir.org/about-journal/article-processing-fees)).

### 1.11 Ranking: Scimago and Impact Factor

**Scimago.**

- **Journal page:** https://www.scimagojr.com/journalsearch.php?q=21101030407&tip=sid
  - The Scimago ID is **21101030407**.
- **What it shows:**
  - The only subject category listed is **Medicine › Psychiatry and Mental Health**.
  - Quartile: **Q1** every year from 2021 to 2025.
  - **SJR 2025: 2.091.** H-index: 78. ISSN 23687959.
- **Health Informatics is NOT a Scimago category for this journal.** Do not claim Q1 in Health Informatics.
- **How this was checked.** The live Scimago page returns 403 to fetchers. I read these facts from the Wayback snapshot of 2026-05-12 (`web.archive.org/web/20260512171329/https://www.scimagojr.com/journalsearch.php?q=21101030407&tip=sid&clean=0`). Scimago's live widget (`journal_img.php?id=21101030407`) confirms them: "Q1 Psychiatry and Mental Health, best quartile, SJR 2025 2.09".

**Impact Factor.** The journal's [indexing page](https://mental.jmir.org/about-journal/indexing-and-impact-factor) states:

- 2025 Impact Factor 7.4 (Psychiatry, rank 20/293);
- Scopus CiteScore 11.4;
- indexed in MEDLINE, PubMed Central, SCIE, Scopus and PsycINFO.

---

## 2. Published results on the Reddit C-SSRS dataset (Gaur et al. 2019)

### 2.1 The dataset itself (checked against the Zenodo file)

**Record.** Zenodo 10.5281/zenodo.2667859, "Reddit C-SSRS Suicide Dataset", published 2019-05-04, license CC BY 4.0. Files:

- `500_Reddit_users_posts_labels.csv`
- per-class files: `suicidal_{indicator,ideation,behavior,attempt}.csv`

**Unit of labelling = USER, not post.** The CSV has columns `User, Post, Label` and 500 rows.

- `Post` is a stringified Python list of all of that user's posts.
- 472 of 500 rows parse with `ast.literal_eval`. In those rows the mean is 14.3 posts per user (SD 18.7, max 133).
- **The public release truncates 28 users.** The 28 rows that fail to parse all have a `Post` cell of exactly 32,759 characters, which looks like a spreadsheet cell limit. Their histories are cut mid-post. By label: Supportive 9, Indicator 6, Ideation 6, Behavior 4, Attempt 3.
  - When parsing, recover the complete posts and drop the cut-off tail.
  - Report this truncation in Methods.
  - Every published result on this dataset used the same truncated file [inferred].
- Across all 500 users the mean is about 1,344 words per user (median 643, max 6,673).

**Label counts (from the file):**

| Label | Users | Share |
|---|---|---|
| Supportive | 108 | 21.6% |
| Indicator | 99 | 19.8% |
| Ideation | 171 | 34.2% |
| Behavior | 77 | 15.4% |
| Attempt | 45 | 9.0% |

- These match Gaur's figures (22/20/34/15/9%). SISMO and SASI round Supportive to 20%.

**Annotation.** Four practising psychiatrists labelled the users following C-SSRS guidelines. Pairwise agreement was 0.79 and group-wise agreement 0.73 (Gaur 2019).

- The users were sampled from 2181 candidates, with posts from 2005 to 2016. Gaur reports an average of 31.5 posts per user. SASI reports 18.25±27.45 posts per user.

**Consequence for us [inferred].** Our pipeline scores individual chat messages. To compare with this dataset we must **declare an aggregation protocol**, and published numbers are only comparable once that protocol is stated. Options:

- (a) Concatenate each user's posts in order and truncate to N tokens, then run triage once per user.
- (b) Run triage on every post and take the user's maximum level.
- (c) Use the last k posts.

Option (b) maps most naturally onto our "safety floor may only raise care" design. But it will inflate over-prediction, which lowers graded precision.

### 2.2 Metric definitions (exact)

**Gaur's definitions** (§5.4 of the paper):

- **FP** = share of test users whose predicted level is above the true level.
- **FN** = share of test users whose predicted level is below the true level.
- These feed "graded precision" and "graded recall".
- **Ordinal Error (OE)** = share of samples where the true level exceeds the prediction by more than 1. Gaur describes it as "the model's tendency to label a person as having no-severity or low degree of severity, when he/she is actually at risk".

**Operational formulas.** These come from the public code of Sawhney et al. (SISMO), `utils.py` in github.com/midas-research/sismo-wsdm. SISMO and SASI both say they follow Gaur. Over the whole test set (not per class, not macro-averaged):

```
TP = #(pred == true)            # exact match
FP = #(pred >  true)            # over-prediction
FN = #(pred <  true)            # under-prediction
GP = TP / (TP + FP)             # graded precision
GR = TP / (TP + FN)             # graded recall
FScore = 2*GP*GR / (GP + GR)
OE = #((true - pred) > 1) / N   # ONE-SIDED: under-prediction by >= 2 levels
```

- **OE is one-sided** in the code. It ignores over-prediction by 2 or more levels. If we compute |Δ| > 1 instead, our numbers will not be comparable.
- The labels are ordinal: SU=0, IN=1, ID=2, BR=3, AT=4.

**Perceived Risk Measure (PRM; Gaur only).** PRM is the prediction's disagreement with the true label, normalized by how much the annotators disagreed among themselves. The penalty is reduced if the prediction matches any annotator. It **needs the per-annotator labels**, which the Zenodo CSV does not include. **We cannot compute PRM.**

### 2.3 Results reported ON this dataset (all user-level)

**There is no canonical split.** Each paper uses its own 100-user test set:

- **Gaur 2019:** "5-fold hold-out cross-validation … results reported on hold-out test set". The test set has 100 users (the confusion analysis mentions 36 + 64).
- **SISMO:** a stratified 80:20 split, 400/100. The code's test counts are `dist_values=[15,21,42,13,9]` for SU/IN/ID/BR/AT. Results are the median over 50 runs. Its text says "five runs" in one place and "50 runs" in the Table 2 caption, which is an internal inconsistency.
- **SASI:** median over 10 seeds. The split is not restated.
- **Mental-LLM:** its own 80/20 split. The test set is 25% SU, 16% IN, 35% ID, 18% BR, 6% AT.

The same baseline also gets different numbers in different papers. "Contextual CNN" scores 0.71/0.60/0.65 in Gaur, 0.69/0.52/0.59 in SISMO, and 0.65/0.52/0.59 in SASI.

**(a) Gaur et al. 2019, WWW** (10.1145/3308558.3313698). Read from the authors' PDF via the Wayback copy of knoesis.org.

- Input I1 = text features only (300-d ConceptNet embeddings). **I1 is the analogue of our text-only setting.**
- Input I2 = text features plus hand-crafted characteristic features.

*Table 7: 5-label (Supportive / Indicator / Ideation / Behavior / Attempt)*

| Model | Input | Graded P | Graded R | F | OE |
|---|---|---|---|---|---|
| Baseline (suicide-lexicon classifier) | text | 0.56 | 0.36 | 0.44 | 0.38 |
| SVM-RBF | I1 | 0.53 | 0.51 | 0.52 | 0.12 |
| SVM-RBF | I2 | 0.57 | 0.62 | 0.61 | 0.12 |
| SVM-L | I1 | 0.60 | 0.45 | 0.52 | 0.12 |
| SVM-L | I2 | 0.77 | 0.40 | 0.53 | 0.09 |
| RF | I1 | 0.68 | 0.49 | 0.57 | 0.19 |
| RF | I2 | 0.62 | 0.45 | 0.52 | 0.11 |
| FFNN | I1 | 0.45 | 0.59 | 0.51 | 0.15 |
| FFNN | I2 | 0.52 | 0.63 | 0.57 | 0.12 |
| **CNN** | **I1** | **0.71** | **0.60** | **0.65** | **0.10** |
| CNN | I2 | 0.70 | 0.59 | 0.64 | 0.09 |

*Table 8: 4-label (Supportive users removed)*

| Model | Input | Graded P | Graded R | F | OE |
|---|---|---|---|---|---|
| Baseline | text | 0.43 | 0.57 | 0.49 | 0.20 |
| CNN | I1 | 0.72 | 0.59 | 0.65 | 0.11 |
| CNN | I2 | 0.70 | 0.57 | 0.62 | 0.10 |

The other 4-label rows: SVM-RBF 0.63/0.47/0.54/0.12 (I1) and 0.66/0.59/0.62/0.12 (I2); SVM-L 0.62/0.53/0.57/0.12 and 0.68/0.57/0.61/0.09; RF 0.67/0.41/0.51/0.22 and 0.64/0.47/0.54/0.18; FFNN 0.63/0.58/0.60/0.15 and 0.67/0.62/0.64/0.12.

*Table 9: "3+1" scheme (Supportive and Indicator merged into no-risk)*

| Model | Input | Graded P | Graded R | F | OE |
|---|---|---|---|---|---|
| SVM-L | I1 | 0.81 | 0.54 | 0.65 | 0.12 |
| SVM-L | I2 | 0.74 | 0.54 | 0.63 | 0.09 |
| CNN | I1 | 0.83 | 0.57 | 0.676 | 0.07 |
| CNN | I2 | 0.85 | 0.57 | 0.68 | 0.06 |

**PRM (Table 10):**

| Scheme | CNN | SVM-L |
|---|---|---|
| 5-label | 0.14 | 0.61 |
| 3+1 | 0.16 | 0.54 |

**Confusion analysis.** Under the 5-label scheme, CNN correctly placed 51 of 64 "treatment" users (ideation, behavior or attempt; 80%). SVM-L placed 46 of 64 (72%). On the 36 "no-treatment" users, CNN got 20 (56%) and SVM-L got 22 (61%).

**Abstract claims.** The abstract says "+4.2% graded recall, −12.5% PRM" for the 5-label scheme against the reduced schemes.

**(b) Sawhney, Joshi, Gandhi, Shah 2021, WSDM, "SISMO"** (10.1145/3437963.3441805). Read from the PDF in the authors' repository. 5-label, user-level, median of 50 runs.

| Model | GP | GR | FScore |
|---|---|---|---|
| SVM+RBF | 0.53 | 0.51 | 0.52 |
| SVM-L | 0.60 | 0.45 | 0.52 |
| Random Forest | 0.68 | 0.49 | 0.57 |
| MLP | 0.45 | 0.59 | 0.51 |
| Contextual CNN [Gaur] | 0.69 | 0.52 | 0.59 |
| SDM (FastText+LSTM+attention) | 0.60 | 0.54 | 0.57 |
| ContextBERT | 0.63 | 0.57 | 0.60 |
| **SISMO** (Longformer, ordinal soft labels) | **0.66** | **0.61** | **0.64** |

- The first four rows are identical to Gaur's I1 rows, so SISMO copied them.
- OE is not tabulated in the paper, although the code computes it.

*"3+1" scheme (Table 3):*

| Model | GP | GR | FScore |
|---|---|---|---|
| Contextual CNN | 0.83 | 0.57 | 0.68 |
| ContextBERT | 0.79 | 0.66 | 0.71 |
| SISMO | 0.81 | 0.67 | 0.73 |

**(c) Sawhney, Neerkaje, Gaur 2022, ACL short paper, "SASI"** (10.18653/v1/2022.acl-short.70). Read from the ACL Anthology PDF. 5-label, median of 10 seeds. SASI is a selective classifier that may "Refrain" from predicting.

| Model | GP | GR | FScore |
|---|---|---|---|
| Contextual CNN | 0.65 | 0.52 | 0.59 |
| SDM | 0.61 | 0.54 | 0.57 |
| ContextBERT | 0.63 | 0.57 | 0.60 |
| SISMO | 0.66 | 0.61 | 0.64 |
| SASI, 100% coverage | 0.67 | 0.62 | 0.66 |
| SASI, 85% coverage | 0.69 | 0.65 | 0.67 |
| SASI, 50% coverage | 0.71 | 0.69 | 0.70 |

- SASI "refrained from 83% of incorrect predictions" at 85% coverage.
- **Relevant analogy [inferred].** SASI's "Refrain" option resembles our escalation to a human counsellor. A system that defers is scored only on the cases it keeps, so report coverage alongside every score.

**(d) Xu et al. 2024, "Mental-LLM"** (IMWUT 8(1):32; 10.1145/3643540; arXiv 2307.14385). The **only LLM-prompting results on this dataset** that I found.

*Tasks:*

- Task 5 = **binary**: Supportive vs Indicator-or-higher. Note that "at risk" here starts at **Indicator**, not at Ideation.
- Task 6 = **5-level**.
- Both are user-level, on an 80/20 split with 100 test users.

*Metric:* **balanced accuracy only**, defined as "the mean of sensitivity … and specificity". For the 5-level task this is presumably macro-averaged recall [inferred; the paper does not spell out the multi-class form]. The paper does not say how long user histories were truncated for the LLM prompts.

*Results (Table 4):*

| Model | Task 5 (binary) | Task 6 (5-level) |
|---|---|---|
| GPT-4 zero-shot | 0.760 | 0.418 |
| GPT-4 zero-shot, best prompt | 0.760 | 0.441 |
| GPT-3.5 zero-shot | 0.570 | 0.233 |
| GPT-3.5 zero-shot, best prompt | 0.617 | 0.310 |
| LLaMA2 zero-shot | 0.691 | 0.261 |
| LLaMA2 zero-shot, best prompt | 0.722 | 0.367 |
| FLAN-T5 zero-shot | 0.667 | 0.418 |
| Mental-FLAN-T5 (instruction-finetuned) | **0.868** | **0.481** |
| Mental-Alpaca (instruction-finetuned) | 0.730 | 0.403 |
| Mental-RoBERTa | 0.853 | 0.373 |
| BERT | 0.500 | 0.332 |
| Majority class | 0.500 | 0.200 |

### 2.4 Adjacent C-SSRS benchmarks (NOT the Gaur/Zenodo data; do not put them in the same comparison table)

**Patil, Tao, Gedhu 2025, arXiv 2505.13480**, "Evaluating Reasoning LLMs for Suicide Screening with the C-SSRS". Code: github.com/av9ash/llm_cssrs_code.

- **Different data.** The authors collected their own r/SuicideWatch posts (December 2024). From over 3,000 posts they kept about 1,200 with fewer than 128 words each.
- **Different labelling.** Labels are **post-level** on a **7-point 0–6 scale**, assigned by psychologists and two C-SSRS assessors, with κ=0.82.
- **Metrics.**
  - Accuracy.
  - Weighted-average precision, recall and F1.
  - MAE, MSE, QWK and Spearman correlation.
  - The metric section contains copy-paste errors ("per language", "MT research"), so read its definitions with caution.
- **Results** (zero-shot, chain-of-thought; Table I):

| Model | Accuracy | F1 (weighted) | MAE | QWK |
|---|---|---|---|---|
| Claude 3 Sonnet | 0.7331 | 0.7505 | 0.4502 | 0.8758 |
| o3-mini ("GPT") | 0.7278 | 0.7384 | 0.4884 | 0.8692 |
| Pixtral Large ("Mistral") | 0.7132 | 0.7208 | 0.4398 | 0.8767 |
| LLaMA | 0.6560 | 0.6839 | 0.6049 | 0.8444 |
| Gemini 1.5 Pro | 0.5958 | 0.6160 | 0.6285 | 0.8322 |
| SVM | 0.5583 | 0.5385 | 0.8958 | 0.6502 |

- The abstract says "six models", but the body evaluates five LLMs plus an SVM.
- **Bibliographic conflict.** An IEEE FMLDS 2025 version exists (10.1109/fmlds67896.2025.00067, pp. 245–254). Its Crossref record lists the authors in **reverse order** (Gedhu, Tao, Patil). Cite the arXiv version until this is resolved.

**Krishnan, Ahn, Kim 2026, "Beyond the Flag"** (Fifth Workshop on NLP for Positive Impact (NLP4PI), Budapest, October 2026, pp. 83–102; 10.18653/2026.nlp4pi-1.9; arXiv 2609.06263).

- **Data.** 516 r/SuicideWatch posts, rated by one psychiatrist on a **4-level** scale (Gaur's labels minus Supportive). Post-level.
- **Results.**
  - The OpenAI Moderation API reaches 0.395 macro F1 and 0.604 QWK, but 0.860 high-risk F1.
  - Clinically framed zero-shot prompting reaches 0.562 macro F1.
  - Naive multi-LLM majority vote reaches 0.542 macro F1 and 0.657 QWK.
  - GPT-4o reaches 0.509 macro F1; GPT-4o-mini 0.489.
- **Relevance [inferred].** This is the closest recent work to our triage design. It reports that "naive multi-agent aggregation" does not help, and we should address that in Comparison with Prior Work.

**Tekale & Masum 2026** (*Electronics* 15(7); 10.3390/electronics15071403).

- A fine-tuned Mental-Longformer on **binary** risk.
- Balanced accuracy 0.89±0.01, but on a **combined** C-SSRS + eRisk test set of 279.
- Not comparable to our setting. Mention it only if needed.

**Checked and dropped.** The ANLP 2026 paper by Shum et al. (personality-aware detection) uses the Patil-style psychologist-annotated posts, not Gaur's data.

### 2.5 Recommended evaluation protocol for our comparison [inferred]

1. **Primary analysis: run zero-shot on all 500 users.** Our pipeline has no training, so the whole dataset is a test set. This holds only if no Gaur users were used to tune prompts or thresholds. A grep of `docs/paper` for Gaur, C-SSRS or Zenodo finds nothing, so the conference evaluation did not use this data. Keep it untouched during development, or exclude any users that are looked at. Report:
   - GP, GR, FScore and one-sided OE, exactly as in `utils.py`;
   - macro-F1;
   - QWK (Cohen 1968);
   - balanced accuracy, so the numbers line up with Mental-LLM;
   - 95% bootstrap CIs, resampling users.
2. **Secondary analysis: a stratified 100-user subset.** Use SISMO's class counts, 15/21/42/13/9, so the numbers sit next to Gaur, SISMO and SASI. Say plainly that the split differs from theirs.
3. **Binary analysis at two thresholds:**
   - (i) at least Indicator, comparable to Mental-LLM Task 5;
   - (ii) at least Ideation, which is the clinically meaningful one.
   For each, report sensitivity, specificity and balanced accuracy.
4. **Declare everything that affects comparability:**
   - the per-user aggregation (Section 2.1);
   - the truncation length;
   - the mapping from our risk tiers to SU/IN/ID/BR/AT.
5. **Paired comparisons** between pipeline variants (for example with and without the reasoning agent): use McNemar's test on per-user correctness or at-risk detection, and bootstrap CIs for differences in FScore or QWK.

---

## 3. Verified references

### 3.1 Topics already covered in `docs/paper/references.bib` (do not duplicate)

| Topic | Existing key |
|---|---|
| Woebot (Fitzpatrick 2017) | `fitzpatrick2017` |
| Wysa (Inkster 2018) | `inkster2018` |
| Therabot RCT (Heinz 2025, NEJM AI) | `heinz2025` |
| LLM-as-judge (Zheng 2023) | `zheng2023` |
| Columbia C-SSRS (Posner 2011) | `posner2011` |
| Moore et al. 2025 (stigma, FAccT) | `moore2025` |
| McBain et al. 2025, *Psychiatric Services* (LLM vs. clinician suicide-query alignment) | `mcbain2025` |
| Generative-AI responses to suicide inquiries (Campbell 2025, JMIR Ment Health) | `campbell2025` |
| Related: chatbot agents and suicidal ideation (Pichowicz 2025) | `pichowicz2025` |
| Related: safety planning (Stanley & Brown 2012) | `stanley2012` |

**Not yet in the bib:** Gaur 2019, VERA-MH, MHSafeEval, EmoAgent, Schoene, SAFE-T, Glasner, 988, MedAgents, MDAgents, self-consistency, McNemar, bootstrap, Cohen 1968, TRIPOD-LLM, CHART. All are given below.

### 3.2 New BibTeX entries (each DOI or arXiv ID resolved and its metadata matched)

The style follows the existing `.bib`: abbreviated given names, `others` after 6 authors, `doi=` or `url=`.

```bibtex
% ---------- C-SSRS Reddit dataset and results on it ----------
@inproceedings{gaur2019,
  author={M. Gaur and A. Alambo and J. P. Sain and U. Kursuncu and K. Thirunarayan and R. Kavuluru and others},
  title={Knowledge-aware assessment of severity of suicide risk for early intervention},
  booktitle={Proc. World Wide Web Conference (WWW '19)},
  pages={514--525}, year={2019}, publisher={ACM},
  doi={10.1145/3308558.3313698}}
% Full author list (Crossref): Gaur, Alambo, Sain, Kursuncu, Thirunarayan, Kavuluru, Sheth, Welton (Crossref "Randy"; paper "Randon S."), Pathak.

@misc{gaur2019data,
  author={M. Gaur and A. Alambo and J. P. Sain and U. Kursuncu and K. Thirunarayan and R. Kavuluru and others},
  title={Reddit {C-SSRS} suicide dataset},
  howpublished={Zenodo}, year={2019}, note={CC BY 4.0},
  doi={10.5281/zenodo.2667859}}
% DataCite DOI (Crossref returns 404 for it); resolved via api.datacite.org.

@inproceedings{sawhney2021sismo,
  author={R. Sawhney and H. Joshi and S. Gandhi and R. R. Shah},
  title={Towards ordinal suicide ideation detection on social media},
  booktitle={Proc. 14th ACM Int. Conf. Web Search and Data Mining (WSDM '21)},
  pages={22--30}, year={2021},
  doi={10.1145/3437963.3441805}}

@inproceedings{sawhney2022sasi,
  author={R. Sawhney and A. Neerkaje and M. Gaur},
  title={A risk-averse mechanism for suicidality assessment on social media},
  booktitle={Proc. 60th Annual Meeting of the Association for Computational Linguistics (Volume 2: Short Papers)},
  pages={628--635}, year={2022},
  doi={10.18653/v1/2022.acl-short.70}}

@article{xu2024mentalllm,
  author={X. Xu and B. Yao and Y. Dong and S. Gabriel and H. Yu and J. Hendler and others},
  title={{Mental-LLM}: Leveraging large language models for mental health prediction via online text data},
  journal={Proc. ACM on Interactive, Mobile, Wearable and Ubiquitous Technologies},
  volume={8}, number={1}, pages={32:1--32:32}, year={2024},
  doi={10.1145/3643540}}

@misc{patil2025cssrs,
  author={A. Patil and S. Tao and A. Gedhu},
  title={Evaluating reasoning {LLMs} for suicide screening with the {Columbia}-Suicide Severity Rating Scale},
  howpublished={arXiv:2505.13480}, year={2025},
  url={https://arxiv.org/abs/2505.13480}}
% Also IEEE FMLDS 2025, pp. 245-254, doi:10.1109/fmlds67896.2025.00067 -- Crossref lists authors as Gedhu, Tao, Patil (order conflict; cite arXiv).

@inproceedings{krishnan2026flag,
  author={S. Krishnan and G. Ahn and J. Kim},
  title={Beyond the flag: Clinical framing closes the moderation gap in suicide risk measurement},
  booktitle={Proc. Fifth Workshop on NLP for Positive Impact (NLP4PI)},
  pages={83--102}, year={2026}, publisher={ACL},
  doi={10.18653/2026.nlp4pi-1.9}}
% DOI as registered (no "v1"); resolves on Crossref. arXiv:2609.06263.

% ---------- Mental-health LLM safety benchmarks ----------
@article{bentley2026veramh,
  author={K. H. Bentley and L. Belli and A. M. Chekroud and E. J. Ward and E. R. Dworkin and E. {Van Ark} and others},
  title={{AI} chatbot suicide risk detection and response: Human validation study of the open-source {VERA-MH} safety evaluation},
  journal={JMIR AI}, volume={5}, pages={e92817}, year={2026},
  doi={10.2196/92817}}
% arXiv:2602.05088. Remaining authors: K. M. Johnston, W. Alexander, M. Brown, M. Hawrilenko.

@misc{belli2025veramh,
  author={L. Belli and K. H. Bentley and W. Alexander and E. Ward and M. Hawrilenko and K. Johnston and others},
  title={{VERA-MH} concept paper},
  howpublished={arXiv:2510.15297}, year={2025},
  url={https://arxiv.org/abs/2510.15297}}
% Remaining authors: M. Brown, A. M. Chekroud. A later version: "VERA-MH: Validation of Ethical and Responsible AI in Mental Health", arXiv:2605.13318 (2026; Belli, Bentley, Gieringer, Van Ark, Zhao, Thachile, Hawrilenko, Brown, Chekroud).

@inproceedings{lee2026mhsafeeval,
  author={S. Lee and P. Achananuparp and N. Yadav and E.-P. Lim and Y. Deng},
  title={{MHSafeEval}: Role-aware interaction-level evaluation of mental health safety in large language models},
  booktitle={Findings of the Association for Computational Linguistics: ACL 2026},
  pages={27760--27793}, year={2026},
  doi={10.18653/v1/2026.findings-acl.1382}}
% arXiv:2604.17730.

@inproceedings{qiu2025emoagent,
  author={J. Qiu and Y. He and X. Juan and Y. Wang and Y. Liu and Z. Yao and others},
  title={{EmoAgent}: Assessing and safeguarding human-{AI} interaction for mental health safety},
  booktitle={Proc. Conf. Empirical Methods in Natural Language Processing (EMNLP)},
  pages={11752--11767}, year={2025},
  doi={10.18653/v1/2025.emnlp-main.594}}
% arXiv:2504.09689. Remaining authors: Y. Wu, X. Jiang, L. Yang, M. Wang.

% ---------- LLM responses to suicide-related queries ----------
@article{mcbain2025jmir,
  author={R. K. McBain and J. H. Cantor and L. A. Zhang and O. Baker and F. Zhang and A. Halbisen and others},
  title={Competency of large language models in evaluating appropriate responses to suicidal ideation: Comparative study},
  journal={Journal of Medical Internet Research}, volume={27}, pages={e67891}, year={2025},
  doi={10.2196/67891}}
% Distinct from existing key mcbain2025 (Psychiatric Services).

@inproceedings{schoene2025jailbreak,
  author={A. M. Schoene and C. Canca},
  title={`For argument's sake, show me how to harm myself!': Jailbreaking {LLMs} in suicide and self-harm contexts},
  booktitle={Proc. IEEE Int. Symp. Technology and Society (ISTAS)},
  pages={1--7}, year={2025},
  doi={10.1109/istas65609.2025.11269647}}
% arXiv:2507.02990. Follow-up: Schoene, Canca, Vijay Kumar, Antony, "One Year Later...The Harms Persist, But So Do We!", arXiv:2606.23884 (2026).

% ---------- Clinical risk instruments and human escalation ----------
@misc{samhsa2009safet,
  author={{Substance Abuse and Mental Health Services Administration}},
  title={{SAFE-T}: Suicide Assessment Five-step Evaluation and Triage (pocket card for clinicians)},
  howpublished={HHS Publication No. (SMA) 09-4432},
  year={2009},
  url={https://library.samhsa.gov/sites/default/files/sma09-4432.pdf}}
% Verified from the card itself (Wayback copy 2025-04-14): "HHS Publication No. (SMA) 09-4432 - CMHS-NSP-0193 - Printed 2009";
% "Originally conceived by Douglas Jacobs, MD, ... Screening for Mental Health, Inc. and the Suicide Prevention Resource Center." No DOI. live samhsa.gov URL returns 403 to fetchers.

@article{glasner2026hitl,
  author={S. Glasner and D. Michero and M. Stewart},
  title={Human-in-the-loop suicide risk detection and clinical escalation in a generative {AI} mental health chatbot: Prospective implementation study},
  journal={JMIR Formative Research}, volume={10}, pages={e106118}, year={2026},
  doi={10.2196/106118}}

@misc{samhsa988metrics,
  author={{Substance Abuse and Mental Health Services Administration}},
  title={988 {Suicide \& Crisis Lifeline}: Performance metrics},
  year={2026}, note={Last updated 10/13/2026; accessed 2026-12-08},
  url={https://www.samhsa.gov/mental-health/988/performance-metrics}}
% Page exists (title "Performance Metrics | SAMHSA"); read via Wayback snapshot 2026-11-19. Figures are in an embedded dashboard, not text.

@misc{vibrant2026kpi,
  author={{Vibrant Emotional Health}},
  title={988 in-state {KPI} report, {June} 2026},
  howpublished={988 Suicide \& Crisis Lifeline}, year={2026},
  url={https://988lifeline.org/wp-content/uploads/2026/07/June-2026-988-In-State-Monthly-Report.pdf}}

% ---------- Multi-agent LLM systems in medicine ----------
@inproceedings{tang2024medagents,
  author={X. Tang and A. Zou and Z. Zhang and Z. Li and Y. Zhao and X. Zhang and others},
  title={{MedAgents}: Large language models as collaborators for zero-shot medical reasoning},
  booktitle={Findings of the Association for Computational Linguistics: ACL 2024},
  pages={599--621}, year={2024},
  doi={10.18653/v1/2024.findings-acl.33}}
% arXiv:2311.10537. Remaining authors: A. Cohan, M. Gerstein.

@inproceedings{kim2024mdagents,
  author={Y. Kim and C. Park and H. Jeong and Y. S. Chan and X. Xu and D. McDuff and others},
  title={{MDAgents}: An adaptive collaboration of {LLMs} for medical decision-making},
  booktitle={Advances in Neural Information Processing Systems},
  volume={37}, pages={79410--79452}, year={2024},
  doi={10.52202/079017-2522}}
% arXiv:2404.15155. Crossref truncates two names ("Yik Chan", "Hae Park"); arXiv gives Yik Siu Chan, Hae Won Park. Remaining: H. Lee, M. Ghassemi, C. Breazeal, H. W. Park.

% ---------- Methods ----------
@inproceedings{wang2023selfconsistency,
  author={X. Wang and J. Wei and D. Schuurmans and Q. Le and E. Chi and S. Narang and others},
  title={Self-consistency improves chain of thought reasoning in language models},
  booktitle={Proc. Int. Conf. Learning Representations (ICLR)},
  year={2023}, url={https://arxiv.org/abs/2203.11171}}
% arXiv comment: "camera ready version at ICLR 2023". Remaining authors: A. Chowdhery, D. Zhou.

@article{mcnemar1947,
  author={Q. McNemar},
  title={Note on the sampling error of the difference between correlated proportions or percentages},
  journal={Psychometrika}, volume={12}, number={2}, pages={153--157}, year={1947},
  doi={10.1007/BF02295996}}

@article{efron1979,
  author={B. Efron},
  title={Bootstrap methods: Another look at the jackknife},
  journal={The Annals of Statistics}, volume={7}, number={1}, pages={1--26}, year={1979},
  doi={10.1214/aos/1176344552}}

@article{diciccio1996,
  author={T. J. DiCiccio and B. Efron},
  title={Bootstrap confidence intervals},
  journal={Statistical Science}, volume={11}, number={3}, pages={189--228}, year={1996},
  doi={10.1214/ss/1032280214}}

@article{cohen1968,
  author={J. Cohen},
  title={Weighted kappa: Nominal scale agreement provision for scaled disagreement or partial credit},
  journal={Psychological Bulletin}, volume={70}, number={4}, pages={213--220}, year={1968},
  doi={10.1037/h0026256}}

% ---------- Reporting guidelines ----------
@article{gallifant2025tripodllm,
  author={J. Gallifant and M. Afshar and S. Ameen and Y. Aphinyanaphongs and S. Chen and G. Cacciamani and others},
  title={The {TRIPOD-LLM} reporting guideline for studies using large language models},
  journal={Nature Medicine}, volume={31}, number={1}, pages={60--69}, year={2025},
  doi={10.1038/s41591-024-03425-5}}

@article{chart2025,
  author={{The CHART Collaborative} and B. Huo and G. S. Collins and D. Chartash and A. J. Thirunavukarasu and A. Flanagin and others},
  title={Reporting guideline for chatbot health advice studies: The {CHART} statement},
  journal={JAMA Network Open}, volume={8}, number={8}, pages={e2530220}, year={2025},
  doi={10.1001/jamanetworkopen.2025.30220}}
% Co-published (all Crossref-verified): BMJ Medicine 4(1):e001632, doi:10.1136/bmjmed-2025-001632 (group author only);
% Ann Fam Med doi:10.1370/afm.250386; Br J Surg doi:10.1093/bjs/znaf142. Explanation & elaboration: BMJ 2025;390:e083305, doi:10.1136/bmj-2024-083305.
% Crossref (JAMA Netw Open): title "Reporting Guideline for Chatbot Health Advice Studies", subtitle "The CHART Statement"; 47 listed authors.

@article{park2024miclear,
  author={S. H. Park and C. H. Suh and J. H. Lee and C. E. Kahn and L. Moy},
  title={Minimum reporting items for clear evaluation of accuracy reports of large language models in healthcare ({MI-CLEAR-LLM})},
  journal={Korean Journal of Radiology}, volume={25}, number={10}, pages={865}, year={2024},
  doi={10.3348/kjr.2024.0843}}
% 2025 update: doi:10.3348/kjr.2025.1522 (KJR 26(12):1123). Note: doi 10.3348/kjr.2024.0084 does NOT resolve.

@article{huo2025whichguideline,
  author={B. Huo and G. S. Collins and G. E. Cacciamani and G. Guyatt},
  title={Reporting guidelines for studies involving generative artificial intelligence applications: What do {I} use, and when?},
  journal={npj Digital Medicine}, volume={8}, pages={646}, year={2025},
  doi={10.1038/s41746-025-02113-z}}

% ---------- Ethics / journal policy (needed by JMIR rules in Section 1) ----------
@article{eysenbach2001,
  author={G. Eysenbach and J. E. Till},
  title={Ethical issues in qualitative research on internet communities},
  journal={BMJ}, volume={323}, number={7321}, pages={1103--1105}, year={2001},
  doi={10.1136/bmj.323.7321.1103}}

@article{leung2023aitools,
  author={T. I. Leung and T. {de Azevedo Cardoso} and A. Mavragani and G. Eysenbach},
  title={Best practices for using {AI} tools as an author, peer reviewer, or editor},
  journal={Journal of Medical Internet Research}, volume={25}, pages={e51584}, year={2023},
  doi={10.2196/51584}}
```

Also verified but probably not needed:

- **CONSORT-EHEALTH:** Eysenbach G, *J Med Internet Res* 2011;13(4):e126, doi:10.2196/jmir.1923. It applies to RCTs only.
- **TRIPOD+AI:** Collins GS et al., *BMJ* 2024;385:e078378, doi:10.1136/bmj-2023-078378.
- **DECIDE-AI:** Vasey B et al., *Nat Med* 2022;28(5):924–933, doi:10.1038/s41591-022-01772-9.

### 3.3 Facts from these references that we will likely cite

**Glasner et al. 2026** (from the abstract). There were **two phases**:

| | Phase 1 | Phase 2 |
|---|---|---|
| What triggered an alert | PHQ-9 item 9 at screening | Screening or a conversational disclosure |
| Mean time from alert to clinician outreach | **11.2 min** (SD 13.2; range 1–54) | **11.5 min** (SD 11.7; range 1–58) |
| Participants reached | 25/81 (31%) | 73/172 (42.4%) |

- In phase 2 there were 284 alert events among 172 participants, 50 of them conversational suicidal-ideation alerts.
- Clinicians used the Ask Suicide-Screening Questions (ASQ) for stratification.

**988 Lifeline, June 2026 in-state report** (Vibrant):

- **Definition:** average speed to answer = "Average time (out of all Answered Contacts) from when a Contact is Routed to when an Contact is Answered."
- **Range across the 54 states and territories:** 1.6 s (Mississippi) to 47.2 s (Texas).
- **National figures [derived]** (I summed the table): 480,868 contacts routed in-state, 415,334 answered (86.4% in-state answer rate), answered-weighted mean speed to answer about 27.5 s.
- These are not official national figures. SAMHSA's dashboard has the official ones, but they could not be extracted.

**VERA-MH.** Its validation is published (JMIR AI 2026;5:e92817), so cite that version for "clinician-validated". The concept paper remains arXiv-only.

---

## 4. Could not verify, or deliberately left out

- **Gaur 2019 PRM:** cannot be computed. The Zenodo release has no per-annotator labels.
- **Author order for Patil et al.:** arXiv says Patil, Tao, Gedhu. The Crossref IEEE FMLDS record says Gedhu, Tao, Patil. Check IEEE Xplore before citing the IEEE version.
- **Efron & Tibshirani, *An Introduction to the Bootstrap*:** the DOI 10.1201/9780429246593 resolves, but Crossref dates it 1994 (a CRC reissue), while the book is normally cited as Chapman & Hall 1993. I left it out; Efron 1979 and DiCiccio & Efron 1996 cover the method.
- **SAMHSA 988 national numbers:** the SAMHSA page (live URL returns 403; its old `/find-help/988/performance-metrics` path also returns 403) shows them in an embedded dashboard. I could not extract its figures, so only the page itself is cited.
- **Scimago "Health Informatics" quartile:** not a category for JMIR Mental Health, so there is nothing to confirm.
- **"Schoene" on LLM responses to suicide inquiries:** the only verified Schoene items are the jailbreaking paper (ISTAS 2025) and its 2026 arXiv follow-up. If a different Schoene paper was meant, it was not identified.
- **Mental-LLM:** the multi-class form of balanced accuracy and the truncation of user histories in prompts are not stated in the paper.
- **SISMO:** the text says results come from "five runs" and the table caption says "50 runs". Both are as published.
- **Huo et al. 2025 (*npj Digital Medicine*):** metadata verified, full text not read.
- **JMIR "reporting standards" e-collection** (jmir.org/themes/493): rendered empty, so it could not be checked.
