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
  subgraph Ask["POST /ask (hybrid.py, v3)"]
    Q[question] --> U[understand<br/>Gemini JSON] & V[embed question]
    V --> VR[vector path: 12 nearest statements<br/>-> document ranking<br/>MAIN SIGNAL]
    U --> L[graph path: link condition<br/>-> COVERS title / section<br/>SECOND SIGNAL]
    VR & L --> F[reciprocal rank fusion<br/>+ adult/child, similar-condition<br/>adjustments; current editions only]
    F --> EV[evidence: chosen guideline(s)<br/>+ vector + full-text + graph<br/>regimens / red flags / referral]
    EV --> AN[answer, cites evidence ids]
    AN --> VAL{validate in code<br/>citations, numbers, misprints}
    VAL -- ok --> R[answer + citations + graph path<br/>+ population + timings]
    VAL -- no answer --> FB[try the vector path's<br/>own evidence]
    FB -- answers --> R
    FB -- no answer --> X[refuse]
    U -- drug named, no condition --> DR[fixed Cypher drug templates]
  end
  E --> Ask
  Neo[(Neo4j AuraDB)] --- D & L & G & EV & DR
```

All Cypher is fixed and parameterised; the LLM never writes queries. The graph can add a candidate, re-order candidates and add evidence, but a failed graph step never removes a candidate or causes a refusal.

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

Expected guideline, page and an exact supporting quote come **from the PDFs** (every quote
verified verbatim by code), not from the pipeline. Each held-out set was run **once** on frozen
code (git tags), against a **vector-only baseline** (same embeddings, same answer prompt and
checks; no graph, no question parsing, no guideline rules). Number accuracy is checked against
the **raw PDF text** of the cited pages. After each round the held-out set became development
data. Full tables: [round 1](docs/eval_round1.md), [round 2](docs/eval_round2.md),
[round 3](docs/eval_round3.md).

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

**Where the graph wins.** Cross-guideline drug questions (recall 52% vs 33% in round 3, 68% vs
40% in round 2). On the 70 development questions, the hybrid also reaches hit@3 of 100% vs
98.3%, and it can choose adult vs child guidelines, separate similar conditions, and label each
answer with its population.

### Why the design changed

1. **v1/v2.1 (graph-first).** The graph decided which guideline could answer. A condition had to
   be linked by matching words (or a proven abbreviation), and only a guideline whose title or a
   section covered it could answer. This kept wrong answers out (100% citation and number
   accuracy, every not-covered question refused). But lay wording broke it: "chickenpox" never
   linked to "varicella", so the system refused questions that vector search answered (round 2:
   77% vs 95% hit@1).
2. **v3 (hybrid).** Vector retrieval became the main path, and the graph became a second signal
   merged by reciprocal rank fusion. A failed link can no longer refuse or remove a candidate.
   The graph is still used where it adds structure:
   - adult vs child guidelines
   - superseded editions excluded
   - similar conditions separated (Type 1/2, STEMI/NSTEMI, acute/chronic,
     pulmonary/extrapulmonary)
   - conflicting values from two guidelines shown side by side
   - graph evidence (regimens, red flags, referral criteria)
   - the drug templates

   Refusal now uses the baseline's own decision: refuse only when the evidence does not answer.
3. **Development check before freezing v3** (70 questions): hit@1 93.1% for both hybrid and
   vector-only, against 89.7% for v2.1. The hybrid's hit@3 was 100% vs 98.3%, and its
   answer-or-refuse accuracy 98.5%, equal to vector-only. Each graph step was tested on its own:
   fusion improved hit@3, while the population and similar-condition steps changed no ranking
   (kept, as they did no harm).

**Development set** (questions used for fixing): 70 questions from the original set and rounds
1 and 2 (`eval/dev_compare_v3.json`).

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
python eval/run_compare.py      # development set: vector-only vs v2.1 vs v3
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

- **The graph adds little to guideline choice.** On held-out condition questions the hybrid ties
  vector search, and is about 3 s slower (question parsing, graph linking, larger evidence). Its
  value is in drug questions, age-group and similar-condition handling, and auditable paths.
- **Everyday wording still fails sometimes.** Both systems refused "thinning hair on the crown"
  and "low sugar in a newborn" in round 3.
- **Symptom-only questions.** These can rank a general guideline ("Fever in children") above
  the specific one ("Acute encephalitis syndrome").
- **Drug templates need a specific drug.** A drug class ("beta blockers") is not linked.
- **Partial coverage.** 30 current guidelines, mostly oncology, are not yet extracted.
- **Extraction is from an LLM.** Doses are checked against the page text layer (about 1% are
  flagged and never quoted as verified). Numbers that exist only inside images cannot be
  checked this way.
- **Conflicting values.** When two documents disagree, both are shown, but the model does not
  always say they differ.
- **Misprints.** Source misprints are flagged, not corrected (e.g. `< 15 mcg/g/min`).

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
| `hybrid.py` (v3, served), `qa.py` (v2.1 path, helpers), `llm.py`, `dose_check.py`, `api.py`, `static/index.html` | question answering, API, UI |
| `eval/`, `docs/eval_round*.md` | test sets, runners, results |
| `docs/dose_flags.tsv`, `docs/merges.tsv`, `docs/merge_review.tsv` | audits for human review |
