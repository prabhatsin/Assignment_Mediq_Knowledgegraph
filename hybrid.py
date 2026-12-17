"""v3: vector-first retrieval with the graph as a second signal.

Guideline selection
  1. vector path (main): the 12 statements nearest to the question across all current
     documents; documents ranked by first appearance (exactly the baseline's ranking)
  2. graph path (second signal): documents whose title or a section covers a condition
     linked from the question; merged with the vector ranking by reciprocal rank fusion.
     A failed link only means the graph adds nothing: it never removes a candidate and
     never causes a refusal.
  3. graph adjustments: adult vs child (from the question's population), and similar
     conditions kept apart (Type 1 / Type 2, STEMI / NSTEMI, acute / chronic, pulmonary /
     extrapulmonary). Superseded editions are never candidates (status = 'current').
Evidence
  the vector path's statements + top vector / full-text matches inside each chosen
  document + graph statements (linked regimens; red flags and referral criteria when the
  question asks for them). Two guidelines are used when no age is given and both an adult
  and a child guideline rank near the top, or when two documents cover the same condition
  (so conflicting values are shown side by side).
Refusal
  only when the answer step finds that the evidence does not answer the question (the
  baseline's decision), or the answer fails the citation / number checks twice.
Drug questions keep the fixed Cypher templates.
"""

from __future__ import annotations

import re
import time

import llm
import qa
from load import base_key

VERSION = "hybrid-v3"
K_RRF = 60
W_VECTOR, W_GRAPH = 1.0, 1.0
TOP_STATEMENTS = 12
MAX_EVIDENCE = 24

# Qualifiers that separate similar conditions. A document whose title / primary condition
# carries one value of a pair while the question carries the other is demoted.
QUALIFIERS = [
    ("type 1", r"\btype (?:1|i)\b|\bt1dm?\b"), ("type 2", r"\btype (?:2|ii)\b|\bt2dm?\b"),
    ("nstemi", r"\bnstemi\b|\bnon st (?:segment )?elevation\b"),
    ("stemi", r"(?<!n)\bstemi\b|(?<!non )\bst (?:segment )?elevation\b"),
    ("acute", r"\bacute\b"), ("chronic", r"\bchronic\b"),
    ("extrapulmonary", r"\bextra ?pulmonary\b"), ("pulmonary", r"(?<!extra)\bpulmonary\b"),
]
PAIRS = [{"type 1", "type 2"}, {"stemi", "nstemi"}, {"acute", "chronic"},
         {"pulmonary", "extrapulmonary"}]
POP_CLASH = {("child", "adult"), ("neonate", "adult"), ("adult", "child"), ("elderly", "child"),
             ("pregnant", "child")}


def qualifiers(text: str) -> set[str]:
    t = " " + base_key(text) + " "
    return {name for name, pat in QUALIFIERS if re.search(pat, t)}


def conflict(q_text: str, doc_text: str) -> bool:
    a, b = qualifiers(q_text), qualifiers(doc_text)
    return any((a & p) and (b & p) and not (a & p & b) for p in PAIRS)


# ----------------------------------------------------------------------------- retrieval

def vector_statements(vec: list[float], k: int = TOP_STATEMENTS) -> list[dict]:
    with qa.session() as s:
        return s.run(
            "CALL db.index.vector.queryNodes('statement_embedding', $k, $v) YIELD node AS s, score "
            "MATCH (s)-[:ON_PAGE]->(:Page)<-[:HAS_PAGE]-(d:Document {status: 'current'}) "
            f"RETURN {qa.STMT}, score ORDER BY score DESC", v=vec, k=k).data()


def documents(ids: list[str]) -> dict[str, dict]:
    with qa.session() as s:
        rows = s.run("MATCH (d:Document) WHERE d.id IN $ids AND d.status = 'current' "
                     "RETURN d.id AS doc, d.title AS title, d.year AS year, d.type AS type, "
                     "d.url AS url, d.population AS population, d.publisher AS publisher, "
                     "coalesce(d.primary_conditions, []) AS primary", ids=ids).data()
    return {r["doc"]: r for r in rows}


def graph_links(question: str, q: qa.Understanding, vec: list[float]) -> list[dict]:
    """Condition links; never raises: a failure just means no graph signal."""
    try:
        links = [l for ls in qa.POOL.map(qa.link_condition, q.conditions[:2]) for l in ls]
        if not links and q.symptoms:
            links = qa.conditions_from_symptoms(q, question, vec)
        return links
    except Exception:  # noqa: BLE001 - the graph is a second signal only
        return []


def rank_documents(question: str, q: qa.Understanding, vec: list[float]):
    """Fused document ranking: (ranked docs with signals, vector statements, links)."""
    vrows = vector_statements(vec)
    vdocs = list(dict.fromkeys(r["doc"] for r in vrows))
    links = graph_links(question, q, vec)
    graph = qa.choose_documents(links, q)[1] if links else []
    gdocs = [g["doc"] for g in graph]
    gmeta = {g["doc"]: g for g in graph}
    meta = documents(list(dict.fromkeys(vdocs + gdocs)))
    q_text = question + " " + " ".join(q.conditions)
    pop = q.population
    out = []
    for d in dict.fromkeys(vdocs + gdocs):
        if d not in meta:
            continue
        score = (W_VECTOR / (K_RRF + vdocs.index(d) + 1) if d in vdocs else 0.0) + \
                (W_GRAPH / (K_RRF + gdocs.index(d) + 1) if d in gdocs else 0.0)
        m = meta[d]
        adj = []
        if (pop, m["population"]) in POP_CLASH:
            score *= 0.5
            adj.append(f"population {m['population']} vs question {pop}")
        if conflict(q_text, m["title"] + " " + " ".join(m["primary"])):
            score *= 0.5
            adj.append("conflicting qualifier (e.g. type 1 vs type 2)")
        g = gmeta.get(d)
        out.append({**m, "score": round(score, 5),
                    "vector_rank": vdocs.index(d) + 1 if d in vdocs else None,
                    "graph_rank": gdocs.index(d) + 1 if d in gdocs else None,
                    "cond": g["cond"] if g else None, "cond_name": g["cond_name"] if g else None,
                    "level": g["level"] if g else "vector", "anchor": g.get("anchor") if g else None,
                    "link": g["link"] if g else None, "adjustments": adj})
    out.sort(key=lambda x: -x["score"])
    return out, vrows, links


def choose(ranked: list[dict], q: qa.Understanding) -> list[dict]:
    if not ranked:
        return []
    chosen = [ranked[0]]
    top3 = ranked[1:3]
    if q.population == "unspecified":
        other = {"child": ("adult", "any"), "adult": ("child",), "any": ("child",)}
        opp = next((r for r in top3 if r["population"] in other.get(ranked[0]["population"], ())
                    and not r["adjustments"]
                    and set(map(base_key, r["primary"])) & set(map(base_key, ranked[0]["primary"]))
                    or (r["population"] in other.get(ranked[0]["population"], ())
                        and r["cond"] and r["cond"] == ranked[0]["cond"])), None)
        if opp:
            chosen.append(opp)
    for r in top3:      # same condition, other document type (e.g. STW + guideline)
        if r not in chosen and r["cond"] and r["cond"] == ranked[0]["cond"] and \
                r["type"] != ranked[0]["type"] and not r["adjustments"]:
            chosen.append(r)
    return chosen


# ----------------------------------------------------------------------------- evidence

def evidence(chosen: list[dict], vrows: list[dict], q: qa.Understanding, question: str,
             vec: list[float]) -> tuple[list[dict], dict]:
    docs = [{**d, "cond": d["cond"]} for d in chosen]
    inside, stats = qa.collect_evidence(docs, q, question, vec)
    extra = []
    conds = [d["cond"] for d in chosen if d["cond"]]
    if conds and q.intent in ("referral", "red_flag", "general", "diagnosis"):
        types = {"referral": ["referral"], "red_flag": ["red_flag"]}.get(q.intent, ["red_flag", "referral"])
        with qa.session() as s:
            extra = s.run(
                "MATCH (s:Statement)-[:ABOUT]->(k:Condition) WHERE k.id IN $conds AND "
                "s.doc_id IN $docs AND s.type IN $types "
                f"RETURN {qa.STMT} LIMIT 6", conds=conds, docs=[d["doc"] for d in chosen],
                types=types).data()
    rows = {}
    chosen_ids = {d["doc"] for d in chosen}
    for r in inside + extra + vrows:
        rows.setdefault(r["id"], r)
    order = {r["id"]: i for i, r in enumerate(inside)}
    vorder = {r["id"]: i for i, r in enumerate(vrows)}

    def rank(i):                       # chosen-guideline evidence first, then vector order
        r = rows[i]
        return (r["doc"] not in chosen_ids, order.get(i, 99), vorder.get(i, 99))
    picked = sorted(rows, key=rank)[:MAX_EVIDENCE]
    meta = documents(list({rows[i]["doc"] for i in picked}))
    ev = []
    for n, sid in enumerate(picked, 1):
        r, d = rows[sid], meta[rows[sid]["doc"]]
        ev.append({"eid": f"E{n}", **r, "title": d["title"], "year": d["year"],
                   "url": f"{d['url']}#page={r['page']}"})
    stats.update(vector_global=len(vrows), graph_red_flag_referral=len(extra), evidence=len(ev))
    return ev, stats


# ----------------------------------------------------------------------------- vector answer

def vector_answer(question: str, vec: list[float]):
    """The vector-only path: the 12 nearest statements across all current documents,
    answered with the same prompt and checks. This is the baseline, and the hybrid's
    fallback before it refuses. Returns (answer or None, evidence, ranked doc ids)."""
    with qa.session() as s:
        rows = s.run(
            "CALL db.index.vector.queryNodes('statement_embedding', 12, $v) YIELD node AS s, score "
            "MATCH (s)-[:ON_PAGE]->(:Page)<-[:HAS_PAGE]-(d:Document {status: 'current'}) "
            f"RETURN {qa.STMT}, d.title AS dtitle, d.year AS year, d.url AS url, "
            "d.population AS population, score ORDER BY score DESC", v=vec).data()
    ranked = list(dict.fromkeys(r["doc"] for r in rows))
    meta = {r["doc"]: r for r in rows}
    docs = [{"doc": d, "title": meta[d]["dtitle"], "year": meta[d]["year"],
             "population": meta[d]["population"], "url": meta[d]["url"]} for d in ranked]
    ev = [{"eid": f"E{i}", **r, "title": r["dtitle"], "url": f"{r['url']}#page={r['page']}"}
          for i, r in enumerate(rows, 1)]
    q = qa.Understanding(is_clinical_question=True, conditions=[], population="unspecified",
                         intent="general", care_level="unspecified")
    ans, _, _, _ = qa.answer(question, q, ev, docs[:3])
    return ans, ev, ranked


# ----------------------------------------------------------------------------- ask

def ask(question: str) -> dict:
    t0 = time.time()
    spend0 = llm.LEDGER.spent
    timings: dict[str, int] = {}
    result = {"question": question, "answer": qa.NOT_COVERED, "abstained": True,
              "guidelines": [], "citations": [], "graph_path": [], "confidence": 0.0,
              "timings_ms": timings, "version": VERSION}

    def done(reason, **extra):
        timings["total"] = round((time.time() - t0) * 1000)
        result.update(extra, reason=reason, latency_ms=timings["total"],
                      cost_usd=round(llm.LEDGER.spent - spend0, 5))
        return result

    def timed(name, fn, *a):
        t = time.time()
        out = fn(*a)
        timings[name] = round((time.time() - t) * 1000)
        return out

    f_q = qa.POOL.submit(timed, "understand", lambda: llm.generate_json(
        "understand", qa.UNDERSTAND, f"Question: {question}", qa.Understanding,
        qa.UNDERSTAND_VERSION, max_out_tokens=1500)[0])
    f_v = qa.POOL.submit(timed, "embed_question", lambda: llm.embed([question], "RETRIEVAL_QUERY")[0])
    q, vec = f_q.result(), f_v.result()
    result["understanding"] = q.model_dump()
    if q.drugs and not q.conditions and not q.symptoms:
        r = qa.drug_question(question, q, t0, timings)
        return done(r.pop("reason"), **r)

    ranked, vrows, links = timed("rank_guidelines", rank_documents, question, q, vec)
    result["ranked_guidelines"] = [
        {"doc_id": d["doc"], "title": d["title"], "score": d["score"],
         "vector_rank": d["vector_rank"], "graph_rank": d["graph_rank"],
         "coverage": d["level"], "adjustments": d["adjustments"]} for d in ranked[:5]]
    chosen = choose(ranked, q)
    if not chosen:
        return done("no evidence retrieved")
    ev, ev_stats = timed("evidence", evidence, chosen, vrows, q, question, vec)
    ans, errors, _, attempt = timed("answer_and_validate", qa.answer, question, q, ev, chosen)
    fallback = False
    if ans is None:
        # same decision as the baseline: refuse only if its evidence does not answer either
        t = time.time()
        ans, ev2, _ = vector_answer(question, vec)
        timings["vector_fallback"] = round((time.time() - t) * 1000)
        if ans is not None:
            ev, fallback, errors, attempt = ev2, True, [], 0

    def path(ds):
        return [f"Question -> Document '{d['title']}' ({d['year']}): vector rank "
                f"{d['vector_rank'] or '-'}, graph rank {d['graph_rank'] or '-'}"
                + (f" via Condition '{d['cond_name']}' <-COVERS[{d['level']}]-" if d["cond"] else "")
                + (f"; adjusted: {', '.join(d['adjustments'])}" if d["adjustments"] else "")
                for d in ds]
    if ans is None:
        return done("evidence does not answer the question" if not errors else
                    f"validation failed after one regeneration: {errors[:3]}",
                    graph_path=path(chosen), evidence=ev, evidence_sources=ev_stats)
    text, cites = qa.render(ans, ev)
    cited = list(dict.fromkeys(c["doc_id"] for c in cites))
    used = [d for d in ranked if d["doc"] in cited]
    meta = documents(cited)
    for d in cited:                      # a cited document outside the top ranks
        if d not in {u["doc"] for u in used}:
            used.append({**meta[d], "level": "vector", "cond_name": None, "score": None,
                         "vector_rank": None, "graph_rank": None, "cond": None, "adjustments": []})
    text += " " + qa.population_note(q, used)
    top = ranked[0]
    conf = 0.9 if top["vector_rank"] == 1 and top["graph_rank"] == 1 else \
        0.75 if top["vector_rank"] and top["graph_rank"] else 0.6
    conf *= (1.0 if attempt == 0 else 0.85) * (0.8 if fallback else 1.0)
    guide = [{"doc_id": d["doc"], "title": d["title"], "year": d["year"], "type": d["type"],
              "population": d["population"], "publisher": d["publisher"], "url": d["url"],
              "matched_condition": d.get("cond_name"), "coverage": d.get("level", "vector"),
              "score": d.get("score")} for d in used]
    p = path(used) + [f"Statement {c['statement_ids'][0]} -ON_PAGE-> Page {c['page']}" for c in cites]
    if fallback:
        p.insert(0, "Answered from the vector evidence (the chosen guideline's evidence did not answer)")
    return done("answered", answer=text, abstained=False, guidelines=guide, citations=cites,
                graph_path=p, confidence=round(conf, 2), evidence=ev,
                evidence_sources=ev_stats, regenerated=attempt > 0, vector_fallback=fallback)
