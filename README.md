# ICMR Clinical Q&A over a Knowledge Graph

**Summary.** Answers clinical questions from official ICMR Standard Treatment Workflows and ICMR / NCDC guidelines, with page-level citations to the official PDFs.
The Neo4j knowledge graph has **23,148 nodes** built from **160 STWs and 4 guidelines**.
Round-3 held-out result: hit@1 **86.4%**, hit@3 100%, citation validity and number accuracy 100%. This **ties** the vector-only baseline on guideline choice, and finds more pages on drug questions (52.2% vs 33.3%).
Live demo: _[link to be added]_ · Screenshots: [desktop](docs/screenshots/stemi_1440px.png), [mobile](docs/screenshots/stemi_375px.png)

> For clinicians and education. Based on ICMR documents. Not a substitute for clinical judgement.

![The UI answering "How is STEMI managed?": answer with numbered citations, guideline card with High (90%) confidence, sources and the evidence trail](docs/screenshots/stemi_1440px.png)

Each sentence the model writes must cite evidence, which code checks before the answer is
shown. Citations render as `[Document, year, page]` and link to that page of the official PDF.
Doses are quoted exactly as printed. When the retrieved evidence does not answer the question,
the system replies **"Not covered in the ICMR documents I have."**

## Assignment requirements

| Requirement | Result | Where to verify |
|---|---|---|
| Graph holds more than 14,000 nodes | 23,148 nodes, 68,105 relationships; 0 orphans, 0 duplicate IDs | `docs/graph_stats.txt`, `python graph_stats.py` |
| Official ICMR sources only; links scraped, not hardcoded | 160 STWs + 4 guidelines from icmr.gov.in (plus the NCDC + ICMR antimicrobial guideline) | `download.py`, `manifest.jsonl`, `docs/phase1_report.txt` |
| Duplicates and editions handled | SHA-256, text and image dedup; superseded editions excluded at build time | `manifest.jsonl`, `data/pages.jsonl` |
| Extraction keeps the page; numbers guarded | image + text layer per page; doses checked against the text layer | `extract.py`, `tests/test_numbers.py` |
| Question retrieves the correct guideline and cites it | round 3 hit@1 86.4% (target 90%: **not met**), citation validity 100% | `docs/eval_round3.md` |
| Number accuracy 100% | 100% in all three rounds, checked against raw PDF text | `docs/eval_round*.md`, `eval/metrics.py` |
| Fixed, parameterised Cypher; no agent framework | the LLM never writes queries; plain Python | `qa.py`, `hybrid.py`, `requirements.txt` |
| `POST /ask`, `GET /stats`, `GET /health`; rate-limited | per-IP and daily limits | `api.py` |
| One-page UI with citations, graph path, node count, examples | served at `/` | `static/index.html` |
| Evaluation against a baseline, held-out sets run once | 3 rounds, each vs vector-only | `docs/eval_round1.md` – `docs/eval_round3.md`, `eval/` |
| Dockerfile; deployed link | Dockerfile built and tested; **not deployed yet** | `Dockerfile` |
| Tests for number guard, dedup, idempotent loading, citation validation, abstention | **partial**: number-guard tests only; idempotent loading checked by reloading (`graph_stats.py`) | `tests/test_numbers.py` |

## The problem

Clinicians need the *right* guideline, not just similar text. The corpus is hard:

- **Flowchart STWs.** One-page infographics whose text layer is in scrambled order, so plain
  text extraction loses which dose belongs to which branch.
- **Confusable guidelines.** Adult vs paediatric, AKI vs CKD, STEMI vs NSTEMI, Type 1 vs
  Type 2 diabetes, pulmonary vs extrapulmonary TB.
- **Duplicates and editions.** The same STW appears individually, inside "(All)" files and
  inside full volumes. The antimicrobial guideline has four editions, and the 2022 link is a
  QR-code placeholder.
- **Source problems.** One link serves the wrong document (ICMR's "Acute Myeloid
  Leukemia" row serves a biosafety-lab guideline). Some PDFs have broken font encodings.
  Some doses are misprinted (`< 15 mcg/g/min`).

## Architecture

```mermaid
flowchart LR
  subgraph Build["Build (offline, cached)"]
    A["download.py<br/>scrape ICMR pages, resumable,<br/>SHA-256 + text + image dedup,<br/>editions marked in manifest.jsonl"] --> B["classify_pages.py<br/>clinical vs cover/contents/<br/>committee/references"]
    B --> C["extract.py<br/>Gemini: page image + text layer<br/>to Pydantic JSON; number guard;<br/>2 image passes if no text layer"]
    C --> D["load.py + normalize.py<br/>current editions only,<br/>synonym merge, COVERS levels,<br/>MERGE / UNWIND into Neo4j"]
    D --> E["index.py<br/>embeddings + vector and<br/>full-text indexes"]
  end
  subgraph Ask["POST /ask (hybrid.py, v3)"]
    Q["question"] --> U["understand<br/>Gemini JSON"] & V["embed question"]
    V --> VR["vector path: 12 nearest statements<br/>to document ranking<br/>MAIN SIGNAL"]
    U --> L["graph path: link condition<br/>to COVERS title / section<br/>SECOND SIGNAL"]
    VR & L --> F["reciprocal rank fusion<br/>+ adult/child and similar-condition<br/>adjustments"]
    F --> EV["evidence: chosen guideline(s)<br/>+ vector + full-text + graph<br/>regimens / red flags / referral"]
    EV --> AN["answer, cites evidence ids"]
    AN --> VAL{"validate in code<br/>citations, numbers, misprints"}
    VAL -- "ok" --> R["answer + citations + graph path<br/>+ population + timings"]
    VAL -- "no answer" --> FB["try the vector path's<br/>own evidence"]
    FB -- "answers" --> R
    FB -- "no answer" --> X["refuse: Not covered"]
    U -- "drug named, no condition" --> DR["fixed Cypher drug templates"]
  end
  E --> Ask
  Neo[("Neo4j AuraDB")] --- D & VR & L & EV & DR
```

All Cypher is fixed and parameterised; the LLM never writes queries. The graph can add a
candidate, re-order candidates and add evidence. A failed graph step never removes a candidate
or causes a refusal.

## Graph schema

| Node | Key properties |
|---|---|
| `Document` | id, title, type (STW / guideline), year, status (always `current` in the graph), url (official PDF), publisher, population, primary_conditions |
| `Page` | id, number, url (`…pdf#page=N`) |
| `Section` | id, title |
| `Statement` | id, text, verbatim, type (diagnosis, treatment, referral, red_flag, investigation, follow_up, prevention, contraindication), flow_path, needs_review, embedding (768-d) |
| `Condition` | id, name, names (what the guidelines call it), aliases (page-listed, unverified), icd_code, embedding |
| `Drug`, `Regimen` (dose, route, frequency, duration, population, indication) | |
| `Symptom`, `Investigation`, `Procedure`, `RedFlag`, `ReferralCriterion` | |
| `Population` (adult, child, adolescent, neonate, pregnant, elderly, all), `CareLevel` (PHC, CHC, district hospital, tertiary), `Specialty` | |

**Relationships:**

- Document structure: `(Document)-[:HAS_PAGE]->(Page)`, `(Document)-[:HAS_SECTION]->(Section)-[:HAS_STATEMENT]->(Statement)`, `(Statement)-[:ON_PAGE]->(Page)`.
- What a document is about: `(Document)-[:COVERS {level: title | section | mentions, primary, statements}]->(Condition)`.
- Clinical facts: `(Statement)-[:ABOUT]->(Condition)`, `(Statement)-[:RECOMMENDS]->(Regimen)-[:USES_DRUG]->(Drug)`, `(Statement)-[:CONTRAINDICATES]->(Drug)`, `(Statement)-[:APPLIES_TO]->(Population)`, `(Statement)-[:AT_LEVEL]->(CareLevel)`, `(Statement)-[:MENTIONS]->(entity)`.
- Condition facts: `(Condition)-[:HAS_SYMPTOM | HAS_RED_FLAG | INVESTIGATED_BY | REFER_WHEN]->(…)`, `(Condition)-[:SUBTYPE_OF]->(Condition)`.
- Other: `(Document)-[:IN_SPECIALTY]->(Specialty)`.

Every clinical relationship stores `doc_id`, `page` and `statement_id`. IDs are deterministic,
every label has a uniqueness constraint, and loading twice changes nothing.

**Editions.** Old editions are excluded at build time through `manifest.jsonl`. `download.py`
marks the antimicrobial 2017, 2019 and 2022 editions and retinoblastoma 2010 as `superseded`, and
only current documents are extracted and loaded. The graph therefore holds **0 `SUPERSEDES`
relationships**; the edition chain lives in `manifest.jsonl` (`supersedes`, `superseded_by`).
Retrieval also filters on `status = 'current'`.

**`COVERS` levels.** `load.py` records three levels:

- `title` (`primary=true`): the condition is named in the document title. A title naming two
  conditions ("Anxiety and OCD") gives two primaries.
- `section`: the condition heads one of the document's sections.
- `mentions`: three or more statements are about it.

**How `hybrid.py` (v3) uses `COVERS`.** `COVERS` no longer decides which guideline may answer;
that was v2.1's rule.

- **Second ranking signal.** The graph path links the question's condition(s), then ranks up
  to 3 documents that cover them at `title` or `section` level. A `title` match scores higher
  than a `section` match, adjusted for population.
- **Fallback when nothing covers the condition.** If no document covers it at those levels, the
  graph path offers documents with a statement that names the condition *and* gives a matching
  treatment or recommendation.
- **Fusion.** That ranking is merged with the vector path's ranking by reciprocal rank fusion.
- **Not a gate.** Any document the vector path finds can be chosen and can answer, whatever its
  `COVERS` level. `mentions`-level links are not used for ranking.

### Node counts (AuraDB, `docs/graph_stats.txt`)

| Label | Nodes | Label | Nodes |
|---|---|---|---|
| Statement | 7,634 | Condition | 1,248 |
| Regimen | 3,260 | Drug | 1,134 |
| Symptom | 2,602 | ReferralCriterion | 858 |
| Investigation | 2,185 | Page | 532 |
| Procedure | 1,832 | Section | 398 |
| RedFlag | 1,262 | Document | 164 |
| Specialty / Population / CareLevel | 28 / 7 / 4 | **Total** | **23,148** |

68,105 relationships. 0 orphans, 0 statements without a page, 0 duplicate IDs, and 0 clinical
relationships missing provenance. Only extracted pages and documents are loaded: there are no
empty `Page` or `Document` nodes, and nothing was split or duplicated to raise the count.

## Evaluation

For the held-out sets, the expected guideline, page and an exact supporting quote come **from
the PDFs**, and every quote was verified verbatim by code; the expectations do not come from
the pipeline. The original 15 development questions also took their facts from the PDF text.

Each held-out set was run **once** on frozen code (git tags), against a **vector-only
baseline**: the same embeddings, the same answer prompt and checks, but no graph, no question
parsing and no guideline rules. Number accuracy is checked against the **raw PDF text** of the
cited pages. After each round the held-out set became development data. Full tables:
[round 1](docs/eval_round1.md), [round 2](docs/eval_round2.md), [round 3](docs/eval_round3.md).

| Held-out, first run | R1 graph-first (v1) | R1 vector-only | R2 graph-first (v2.1) | R2 vector-only | **R3 hybrid (v3)** | **R3 vector-only** |
|---|---|---|---|---|---|---|
| guideline hit@1 | 81.8% | 81.8% | 77.3% | 95.5% | **86.4%** | **86.4%** |
| guideline hit@3 | 95.5% | 100% | 77.3% | 100% | **100%** | **100%** |
| answer-or-refuse accuracy | 88% | 92% | 80% | 100% | **92%** | **92%** |
| citation validity | 100% | 100% | 100% | 100% | 100% | 100% |
| number accuracy | 100% | 100% | 100% | 100% | 100% | 100% |
| median latency | 8.9 s | 4.6 s | 5.9 s | 3.1 s | 7.3 s | 4.0 s |
| drug questions: recall of expected pages | – | – | 67.7% | 40.3% | **52.2%** | 33.3% |
| drug questions: precision | – | – | 100% | 100% | 94.5% | 96.9% |

Round 3 has 25 new condition questions, 11 of them in everyday words ("white patches on the
skin" for vitiligo, "coughing up blood" for haemoptysis), plus 5 new drug questions.

**Where the baseline wins.**
- In rounds 1 and 2 the graph-first design lost to vector search, decisively in round 2.
- In round 3 the hybrid only **ties** it on condition questions, and is about 3 s slower.
- On drug questions the baseline was more precise, and it answered a drug-class question
  ("beta blockers") that the drug templates could not link.

**Where the graph wins.** Cross-guideline drug questions (recall 52.2% vs 33.3% in round 3,
67.7% vs 40.3% in round 2). On the 70 development questions, the hybrid also reaches hit@3 of
100% vs 98.3%, and it can choose adult vs child guidelines, separate similar conditions, and
label each answer with its population.

### Why the design changed

1. **v1/v2.1 (graph-first).** The graph decided which guideline could answer. A condition had to
   be linked by matching words (or a proven abbreviation), and only a guideline whose title or a
   section covered it could answer. This kept wrong answers out (100% citation and number
   accuracy, every not-covered question refused). But lay wording broke it: "chickenpox" never
   linked to "varicella", so the system refused questions that vector search answered (round 2:
   77.3% vs 95.5% hit@1).
2. **v3 (hybrid).** Vector retrieval became the main path, and the graph became a second signal
   merged by reciprocal rank fusion. A failed link can no longer refuse or remove a candidate.
   The graph is still used where it adds structure:
   - adult vs child guidelines
   - similar conditions separated (Type 1/2, STEMI/NSTEMI, acute/chronic,
     pulmonary/extrapulmonary)
   - conflicting values from two guidelines shown side by side
   - graph evidence (regimens, red flags, referral criteria)
   - the drug templates

   Superseded editions never reach the graph: they are excluded at build time through
   `manifest.jsonl`. Refusal now uses the baseline's own decision: refuse only when the
   evidence does not answer.
3. **Development check before freezing v3** (70 questions): hit@1 93.1% for both hybrid and
   vector-only, against 89.7% for v2.1. The hybrid's hit@3 was 100% vs 98.3%, and its
   answer-or-refuse accuracy 98.5%, equal to vector-only. Each graph step was tested on its own:
   fusion improved hit@3, while the population and similar-condition steps changed no ranking
   (kept, as they did no harm).

**Development set** (questions used for fixing): 70 questions from the original set and rounds
1 and 2 (`eval/dev_compare_v3.json`).

### What "cites" and "refuses" mean in the code

- **Citations.** `qa.validate()` rejects any model-written sentence that cites no evidence or an
  unknown evidence id, and any number not found in its cited, verified evidence. A failing
  answer is regenerated once; if it fails again, the system refuses.
- **Lines added by code are not cited:** dose warnings (⚠), the "Applies to: …" population line,
  and the heading line of drug-template answers. Each row of a drug-template list is cited.
- **Refusals.** There is no separate coverage check. The system refuses when the answer step
  judges that the retrieved evidence does not answer the question (after also trying the vector
  path's own evidence), or when the answer fails validation twice. A topic with no loaded
  guideline is usually refused this way, but that is the answer step's judgement, not a rule.

## What is and is not covered

**Covered (extracted, loaded and searchable):**

- All 160 current ICMR STWs across 27 specialty groups.
- Guidelines for Management of Type 1 Diabetes (2022) and Type 2 Diabetes (2018).
- National Treatment Guidelines for Antimicrobial Use, Version 2.0 (NCDC + ICMR, Nov 2025).
- Consensus Document for Management of Breast Cancer.

**In the manifest but not yet extracted** (30 current guidelines): most oncology consensus
documents (cervix, colorectal, gastric, ovarian, prostate, lymphoma, myeloma and others),
Index-TB, celiac disease, rickettsial diseases, carbapenem-resistant infections, INOSA,
Candida auris, haematopoietic cell transplantation, antimicrobial stewardship and hospital
infection control. Questions on these topics are usually refused, because the evidence
retrieved from other documents does not answer them. Extracting them is one command and about
$0.02 per page.

**Not used:**

- Superseded editions: antimicrobial 2017, 2019 and 2022 (the 2022 link is a placeholder),
  and retinoblastoma 2010.
- The mislinked "AML" file.
- The old Urology (All) link, which is dead.

## How to run

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # add GEMINI_API_KEY and the AuraDB credentials

python download.py              # scrape + download + dedup  -> manifest.jsonl
python classify_pages.py        # clinical vs non-clinical pages
python extract.py --pilot --dry-run           # plan and cost; then without --dry-run
python extract.py --docs <doc_id> --budget 5  # extract more documents (stops at the budget)
python load.py                  # load the cache into Neo4j (safe to rerun)
python index.py                 # embeddings + vector/full-text indexes
python graph_stats.py           # -> docs/graph_stats.txt

uvicorn api:app --port 8000     # UI at http://127.0.0.1:8000
pip install pytest && pytest -q tests/        # number-guard unit tests (pytest is not in requirements.txt)
python eval/run_compare.py      # development set: vector-only vs v2.1 vs v3 (makes Gemini calls)
```

**Held-out evaluation** (refuses to run if the retrieval code differs from the freeze manifest,
or if the output file already exists, so each set runs once):

```bash
python eval/run_heldout.py --system hybrid \
    --questions eval/round3_heldout_questions.jsonl \
    --freeze eval/FROZEN_retrieval_v3.sha256 \
    --out eval/round3_heldout_results.json
```

For a new round, use a new questions file and a new `--out` path.

**API:**

- `POST /ask {"question": "..."}` returns: the answer; the cited guidelines with population and
  how each was ranked (vector rank, graph rank); citations with official PDF page links; the
  graph path; confidence; and per-step timings.
- `GET /stats` returns live node counts. `GET /health` reports database and configuration status.

## Deployment

The Docker image contains the code, the UI and two metadata files. It has **no PDFs, no `.env`
and no cache**: citations link to the official ICMR / NCDC PDF URLs with `#page=N`, and secrets
are passed at run time.

```bash
docker build -t icmr-qa .
mkdir -p ./icmr-data                  # host folder for persistent state (owned by UID 1000)
docker run --env-file .env \
  -e ASK_COUNTER_FILE=/app/data/cache/ask_counter.json \
  -e SPEND_LEDGER=prod -e SPEND_LIMIT_USD=5 \
  -v "$PWD/icmr-data:/app/data/cache" \
  -p 8000:8000 icmr-qa
```

What the code supports:

- **Port.** The container listens on 8000, fixed in the Dockerfile `CMD`; map it with `-p`.
  There is no `PORT` variable.
- **State directory.** `data/cache/` under the app folder (`/app/data/cache` in the image) holds
  the Gemini response cache, the embedding cache and the spend ledger. There is no `DATA_DIR`
  variable, so the path is fixed.
  - Mount a **host folder owned by UID 1000**, the app user: tested, works.
  - A **named Docker volume fails** at start-up with `PermissionError: /app/data/cache/spend`,
    because the image does not create that folder and the app runs as a non-root user (tested).
    The fix, not applied here, is to create and `chown` `/app/data/cache` in the Dockerfile
    before `USER app`.
- **Spend cap.** `SPEND_LIMIT_USD` (default 0.80) and `SPEND_LEDGER` (default
  `phase4-round4`). Before each Gemini call the ledger checks that the call cannot push total
  spend past the limit; if it would, `/ask` returns 503. The ledger is cumulative per name, so
  use a fresh `SPEND_LEDGER` name for production. There is no `PROD_SPEND_LIMIT` variable.
- **Daily cap.** `ASK_DAILY_LIMIT` (default 200) limits total `/ask` calls per UTC day, counted
  in `ASK_COUNTER_FILE` (default `/app/data/ask_counter.json` in the image). Point it inside the
  mounted folder so the count survives restarts.
- **Per-client limit.** 10 questions per minute per IP, fixed in `api.py`.
- **Example questions.** The UI's 6 example questions are sent to `/ask` live; there is no
  pre-cached answer set. Every answer is cached on disk in `data/cache/qa/` after its first call,
  so asking the examples once with the state folder mounted makes later clicks free and fast.

## Limitations

- **The graph adds little to guideline choice.** On held-out condition questions the hybrid ties
  vector search, and is about 3 s slower (question parsing, graph linking, larger evidence). Its
  value is in drug questions, age-group and similar-condition handling, and auditable paths.
- **Everyday wording still fails sometimes.** Both systems refused "thinning hair on the crown"
  and "low sugar in a newborn" in round 3.
- **Symptom-only questions.** These can rank a general guideline ("Fever in children") above
  the specific one ("Acute encephalitis syndrome").
- **Drug templates need a specific drug.** A drug class ("beta blockers") is not linked.
- **Partial coverage.** 30 current guidelines, mostly oncology, are not yet extracted.
- **Extraction is from an LLM.** Numbers are checked against the page's text layer: 36 of
  7,634 statements (0.5%) are marked `needs_review` and their numbers are never quoted as
  verified. Numbers that exist only inside images cannot be checked this way.
- **Conflicting values.** When two documents disagree, both are shown, but the model does not
  always say they differ.
- **Misprints.** Source misprints are flagged, not corrected (e.g. `< 15 mcg/g/min`).
- **Tests.** Only the number guard has unit tests.

## What changes at 10 million nodes

- **Database.** Move off AuraDB Free to a sized Neo4j cluster, with read replicas for queries.
- **Loading.** Replace whole-graph rebuilds with incremental, per-document loads keyed on page
  hashes, and bulk import (`neo4j-admin import`) for the first load.
- **Vector search.** Partition by specialty and current status, or move vectors to a dedicated
  ANN store. Filter by document before the vector search, not after it, as the current
  `queryNodes` then filter approach does.
- **Synonyms.** Entity resolution becomes the bottleneck: use a curated terminology (SNOMED CT /
  ICD-11 mappings) instead of pairwise string checks, and send uncertain merges to a review
  queue.
- **Extraction.** Run as a batch job (Batch API at half price), with a page-hash cache and
  per-document budgets, and parallel ingestion workers.
- **Evaluation.** Generate test questions per specialty, and keep frozen held-out sets per
  release.
- **Serving.** Cache answers by normalised question and guideline version. Precompute `COVERS`
  and drug indexes. Add query-time timeouts and per-step budgets.

## Repository map

| Path | What |
|---|---|
| `download.py`, `manifest.jsonl`, `data/pages.jsonl`, `docs/phase1_report.txt` | corpus, dedup, editions |
| `classify_pages.py`, `data/page_class.jsonl`, `docs/nonclinical_pages.txt` | page filter |
| `extract.py`, `pilot_report.py`, `docs/pilot_report.md`, `scripts/` | Gemini extraction, number guard, pilot |
| `normalize.py`, `load.py`, `index.py`, `graph_stats.py`, `docs/graph_stats.txt` | graph |
| `hybrid.py` (v3, served), `qa.py` (v2.1 path and shared helpers), `llm.py`, `dose_check.py` | question answering |
| `api.py`, `static/index.html`, `Dockerfile` | API, UI, container |
| `eval/`, `docs/eval_round1.md` – `docs/eval_round3.md` | test sets, runners, results |
| `tests/test_numbers.py` | number-guard unit tests |
| `docs/dose_flags.tsv`, `docs/merges.tsv`, `docs/merge_review.tsv` | audits for human review |
