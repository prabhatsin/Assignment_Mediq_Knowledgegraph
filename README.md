# ICMR Clinical Q&A over a Knowledge Graph

Answers clinical questions **only** from official ICMR Standard Treatment Workflows (STWs) and
ICMR / NCDC treatment guidelines. Every sentence cites `[Document, year, page]`, links to
that page of the official PDF, quotes doses exactly as printed, and the system says
**"Not covered in the ICMR documents I have."** when the documents do not cover the question.

> For clinicians and education. Based on ICMR documents. Not a substitute for clinical judgement.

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
    A[download.py<br/>scrape ICMR pages, resumable,<br/>SHA-256 + text + image dedup,<br/>editions & SUPERSEDES] --> B[classify_pages.py<br/>clinical vs cover/contents/<br/>committee/references]
    B --> C[extract.py<br/>Gemini: page image + text layer<br/>-> Pydantic JSON; number guard;<br/>2 image passes if no text layer]
    C --> D[load.py + normalize.py<br/>synonym merge, COVERS levels,<br/>MERGE / UNWIND into Neo4j]
    D --> E[index.py<br/>embeddings + vector &<br/>full-text indexes]
  end
  subgraph Ask["POST /ask (qa.py)"]
    Q[question] --> U[understand<br/>Gemini JSON] & V[embed question]
    U --> L[link condition<br/>full-text + vector,<br/>words must match]
    L --> G[choose guideline<br/>title >> section,<br/>population-aware]
    G --> EV[evidence<br/>graph + top-8 vector +<br/>top-4 full-text, RRF rerank]
    V --> EV
    EV --> AN[answer<br/>cites evidence ids]
    AN --> VAL{validate in code<br/>citations, numbers}
    VAL -- ok --> R[answer + citations<br/>+ graph path + population]
    VAL -- fail twice --> X[abstain]
    U -- drug, no condition --> DR[fixed Cypher drug templates]
  end
  E --> Ask
  Neo[(Neo4j AuraDB)] --- D & L & G & EV & DR
```

All Cypher is fixed and parameterised; the LLM never writes queries.

## Graph schema

| Node | Key properties |
|---|---|
| `Document` | id, title, type (STW / guideline), year, status (current / superseded), url (official PDF), publisher, population, primary_conditions |
| `Page` | id, number, url (`…pdf#page=N`) |
| `Section` | id, title |
| `Statement` | id, text, verbatim, type (diagnosis, treatment, referral, red_flag, investigation, follow_up, prevention, contraindication), flow_path, needs_review, embedding (768-d) |
| `Condition` | id, name, names (what the guidelines call it), aliases (page-listed, unverified), icd_code, embedding |
| `Drug`, `Regimen` (dose, route, frequency, duration, population, indication) | |
| `Symptom`, `Investigation`, `Procedure`, `RedFlag`, `ReferralCriterion` | |
| `Population` (adult, child, adolescent, neonate, pregnant, elderly, all), `CareLevel` (PHC, CHC, district hospital, tertiary), `Specialty` | |

**Relationships:**

- Document structure: `(Document)-[:HAS_PAGE]->(Page)`, `(Document)-[:HAS_SECTION]->(Section)-[:HAS_STATEMENT]->(Statement)`, `(Statement)-[:ON_PAGE]->(Page)`.
- What a document is about: `(Document)-[:COVERS {level: title | section | mentions, primary}]->(Condition)`.
- Clinical facts: `(Statement)-[:ABOUT]->(Condition)`, `(Statement)-[:RECOMMENDS]->(Regimen)-[:USES_DRUG]->(Drug)`, `(Statement)-[:CONTRAINDICATES]->(Drug)`, `(Statement)-[:APPLIES_TO]->(Population)`, `(Statement)-[:AT_LEVEL]->(CareLevel)`, `(Statement)-[:MENTIONS]->(entity)`.
- Condition facts: `(Condition)-[:HAS_SYMPTOM | HAS_RED_FLAG | INVESTIGATED_BY | REFER_WHEN]->(…)`, `(Condition)-[:SUBTYPE_OF]->(Condition)`.
- Other: `(Document)-[:SUPERSEDES]->(Document)`, `(Document)-[:IN_SPECIALTY]->(Specialty)`.

Every clinical relationship stores `doc_id`, `page` and `statement_id`. IDs are deterministic,
every label has a uniqueness constraint, and loading twice changes nothing.

**`COVERS` levels decide which guideline may answer:**

- `title` (`primary=true`): the condition is named in the document title. A title naming two
  conditions ("Anxiety and OCD") gives two primaries.
- `section`: the condition heads one of the document's sections.
- `mentions`: three or more statements are about it. This is **never** enough to answer, unless
  a statement names the condition and gives a treatment or recommendation for it.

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

Expected guideline, page and an exact supporting quote were taken **from the PDFs** (every
quote verified verbatim by code), not from the pipeline. Each held-out set was run **once**
on frozen code (git tags) against a **vector-only baseline**. The baseline uses the same
embeddings, the same answer prompt and the same validation, but no graph, no question parsing
and no guideline rules. Number accuracy is checked against the **raw PDF text** of the cited
pages.

**Round 1** (`retrieval-frozen-v1`, 25 questions; details in [docs/eval_round1.md](docs/eval_round1.md)):

| | System | Vector-only |
|---|---|---|
| guideline hit@1 | 81.8% | 81.8% |
| guideline hit@3 | 95.5% | **100%** |
| citation validity | 100% | 100% |
| number accuracy | 100% | 100% |
| abstention accuracy | 88% | **92%** |
| median latency | 8.9 s | **4.6 s** |

**Round 2** (`retrieval-frozen-v2.1`, 25 new questions + 5 drug questions; details in [docs/eval_round2.md](docs/eval_round2.md)):

| | System | Vector-only |
|---|---|---|
| guideline hit@1 | 77.3% | **95.5%** |
| guideline hit@3 | 77.3% | **100%** |
| cited expected page | 77.3% | **100%** |
| citation validity | 100% | 100% |
| number accuracy | 100% | 100% |
| abstention accuracy | 80% | **100%** |
| median latency | 5.9 s | **3.1 s** |
| *drug questions:* precision of cited pages | 100% | 100% |
| *drug questions:* recall of expected pages | **67.7%** | 40.3% |

**Where the baseline wins, and why.** In round 2 the baseline was clearly better on condition
questions. The system refuses when its strict condition linking finds no match: it accepts a
condition only when the words match or the question uses a proven abbreviation, and it has no
knowledge of lay synonyms. For example:

- "chickenpox" vs the STW's "varicella"
- "alcohol withdrawal" vs "alcohol use disorder"
- "upper GI bleeding" vs "GI bleed"

The same strictness keeps wrong merges and wrong answers out. Every not-covered question was
refused, citation validity was 100%, and number accuracy was 100%. On these sets, though, it
cost more than it saved.

The graph wins on cross-guideline drug questions (recall 67.7% vs 40.3%). It also wins on
confusable pairs and guideline choice in round 1, where the baseline picked the
interventional-radiology stroke STW over the neurology one.

**Development set** (40 questions: the original 15 plus round 1's 25, used for fixing): 39/40
before freezing v2. The remaining miss is a symptom-only question whose answer sits in a
document where the matched condition is only a mention.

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
infection control. Questions on these topics are answered "Not covered". Extracting them is
one command and about $0.02 per page.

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
pytest -q tests/                # number-guard unit tests
python eval/run_dev.py          # development set
```

**Docker** (no PDFs in the image; secrets passed at run time):

```bash
docker build -t icmr-qa .
docker run --env-file .env -p 8000:8000 icmr-qa
```

**API:**

- `POST /ask {"question": "..."}` returns: the answer; the cited guidelines with population and
  coverage level; citations with official PDF page links; the graph path; confidence; and
  per-step timings.
- `GET /stats` returns live node counts. `GET /health` reports database and configuration status.
- `/ask` is rate-limited to 10 questions per minute per IP, and to `ASK_DAILY_LIMIT` calls per
  UTC day overall (set in `.env`).

## Limitations

- **No synonym knowledge** beyond spelling variants, curated drug synonyms and abbreviations
  the documents define. This is the main cause of false refusals (round 2).
- **Partial coverage.** 30 current guidelines are not yet extracted.
- **Extraction is from an LLM.** Doses are checked against the page's text layer: 0.9–1.2% of
  numbers are flagged `needs_review` and never quoted as verified. Numbers that exist only
  inside images cannot be verified this way.
- **Symptom-only questions** depend on statements linked to the right condition. If the right
  guideline only mentions that condition, it cannot be chosen.
- **Two documents disagree.** When they give different values, both are shown with citations,
  but the model does not always say explicitly that they differ.
- **Source misprints are not corrected,** only flagged (e.g. `< 15 mcg/g/min`).
- **Latency** is 3–9 s, dominated by the two Gemini calls.

## What changes at 10 million nodes

- **Database.** Move off AuraDB Free to a sized Neo4j cluster, with read replicas for queries.
- **Loading.** Replace whole-graph rebuilds with incremental, per-document loads keyed on page
  hashes, and bulk import (`neo4j-admin import`) for the first load.
- **Vector search.** Partition by specialty and current status, or move vectors to a dedicated
  ANN store. Filter by document before the vector search, not after it, as the current
  `queryNodes` then filter approach does.
- **Synonyms.** Entity resolution becomes the bottleneck: use a curated terminology (SNOMED CT /
  ICD-11 mappings) instead of pairwise string checks. Keep the "words must match or a proven
  abbreviation" rule as the gate, and send uncertain merges to a review queue.
- **Extraction.** Run as a batch job (Batch API at half price), with a page-hash cache and
  per-document budgets, and parallel ingestion workers.
- **Evaluation.** Generate test questions per specialty, and keep frozen held-out sets per
  release.
- **Serving.** Cache answers by normalised question and guideline version. Precompute `COVERS`
  and drug indexes. Add query-time timeouts and per-step budgets.

## Repository map

| Path | What |
|---|---|
| `download.py`, `manifest.jsonl`, `data/pages.jsonl` | corpus, dedup, editions |
| `classify_pages.py`, `docs/nonclinical_pages.txt` | page filter |
| `extract.py` | Gemini extraction, number guard |
| `normalize.py`, `load.py`, `index.py`, `graph_stats.py` | graph |
| `qa.py`, `llm.py`, `dose_check.py`, `api.py`, `static/index.html` | question answering, API, UI |
| `eval/`, `docs/eval_round*.md` | test sets, runners, results |
| `docs/dose_flags.tsv`, `docs/merges.tsv`, `docs/merge_review.tsv` | audits for human review |
