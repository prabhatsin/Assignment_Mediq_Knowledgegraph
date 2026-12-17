"""Shared evaluation code: the system, the vector-only baseline and the metrics.

Condition questions (answerable = has an expected document):
  hit@1, hit@3          guideline ranking
  cited expected page   an expected (document, page) is among the citations
  citation validity     cited statement exists, is ON_PAGE the cited page, document current
  number accuracy       every number in the answer appears in the raw PDF text of a cited page
  abstention accuracy   abstained on not-covered, answered on answerable
Drug questions (cross-guideline):
  precision             share of cited pages whose raw PDF text contains the drug name
  recall                share of expected (document, page) pairs that are cited
"""

from __future__ import annotations

import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pymupdf  # noqa: E402

import llm  # noqa: E402
import qa  # noqa: E402
from extract import page_norm, present, quantities  # noqa: E402

MANIFEST = {d["doc_id"]: d for d in map(json.loads, (ROOT / "manifest.jsonl").open())}


def load_questions(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.open() if l.strip()]


# ----------------------------------------------------------------------------- runners

def system(question: str) -> dict:
    t0 = time.time()
    r = qa.ask(question)
    return {"abstained": r["abstained"], "answer": r["answer"], "citations": r["citations"],
            "ranked": ([g["doc_id"] for g in r["guidelines"]] if not r["abstained"] else []) +
                      [g["doc_id"] for g in r.get("ranked_guidelines", [])],
            "reason": r.get("reason"), "mode": r.get("mode", "condition"),
            "timings_ms": r.get("timings_ms"), "latency_s": round(time.time() - t0, 2)}


def hybrid_runner(question: str) -> dict:
    """v3 hybrid: scored on its fused document ranking, as the baseline is on its own."""
    import hybrid
    t0 = time.time()
    r = hybrid.ask(question)
    return {"abstained": r["abstained"], "answer": r["answer"], "citations": r["citations"],
            "ranked": [g["doc_id"] for g in r.get("ranked_guidelines", [])],
            "reason": r.get("reason"), "mode": r.get("mode", "condition"),
            "timings_ms": r.get("timings_ms"), "latency_s": round(time.time() - t0, 2)}


def baseline(question: str) -> dict:
    """Vector-only: nearest statements across all current documents -> same answer step
    (same prompt, same validation). No graph, no question parsing, no guideline rules.
    Shared with the hybrid (hybrid.vector_answer), so both build identical prompts."""
    import hybrid
    t0 = time.time()
    vec = llm.embed([question], "RETRIEVAL_QUERY")[0]
    ans, ev, ranked = hybrid.vector_answer(question, vec)
    out = {"abstained": ans is None, "ranked": ranked[:3], "citations": [],
           "answer": qa.NOT_COVERED, "mode": "condition"}
    if ans is not None:
        out["answer"], out["citations"] = qa.render(ans, ev)
    out["latency_s"] = round(time.time() - t0, 2)
    return out


# ----------------------------------------------------------------------------- checks

def page_text(doc: str, page: int) -> str:
    with pymupdf.open(ROOT / MANIFEST[doc]["file"]) as pdf:
        return pdf[page - 1].get_text()


def citation_valid(c: dict) -> bool:
    with qa.session() as s:
        n = s.run("UNWIND $ids AS sid MATCH (st:Statement {id: sid})-[:ON_PAGE]->(p:Page "
                  "{number: $page})<-[:HAS_PAGE]-(d:Document {id: $doc, status: 'current'}) "
                  "RETURN count(st)", ids=c["statement_ids"], page=c["page"],
                  doc=c["doc_id"]).single()[0]
    return n == len(c["statement_ids"])


def answer_numbers(text: str) -> list[tuple[str, str]]:
    """Numbers in the answer body: citations, warnings and the population line removed."""
    body = re.sub(r"\[[^\]]*\]", " ", text)
    body = re.sub(r"⚠[^⚠]*?verify before use\.|⚠[^\n]*?source page\.", " ", body)
    body = re.sub(r"Applies to:.*$", " ", body, flags=re.S)
    return quantities(body)


def score(q: dict, r: dict) -> dict:
    if q.get("kind") == "drug":
        return score_drug(q, r)
    exp = {d for d, _ in q["expected"]}
    answerable = bool(exp)
    top = r["ranked"][:1] if not r["abstained"] else []
    out = {"hit1": answerable and bool(set(top) & exp),
           "hit3": answerable and bool(set(r["ranked"][:3]) & exp),
           "abstain_ok": r["abstained"] != answerable}
    exp_pages = {(d, p) for d, ps in q["expected"] for p in ps}
    out["page_hit"] = any((c["doc_id"], c["page"]) in exp_pages for c in r["citations"])
    out["citations"] = [citation_valid(c) for c in r["citations"]]
    if not r["abstained"] and r["citations"]:
        raw = page_norm(" ".join(page_text(c["doc_id"], c["page"]) for c in r["citations"]))
        out["numbers"] = [present(n, u, raw) != "missing" for n, u in answer_numbers(r["answer"])]
    else:
        out["numbers"] = []
    return out


def score_drug(q: dict, r: dict) -> dict:
    pat = re.compile(q["drug_pattern"], re.I)
    cited = {(c["doc_id"], c["page"]) for c in r["citations"]}
    on_page = [bool(pat.search(page_text(d, p))) for d, p in cited]
    exp = {(d, p) for d, p in q["expected_pages"]}
    return {"precision": on_page, "recall_hits": len(exp & cited), "recall_total": len(exp),
            "citations": [citation_valid(c) for c in r["citations"]], "abstained": r["abstained"]}


def summarise(name: str, rows: list[dict]) -> dict:
    cond = [x for x in rows if x["q"].get("kind") != "drug"]
    ans = [x for x in cond if x["q"]["expected"]]
    cites = [v for x in cond for v in x["s"]["citations"]]
    nums = [v for x in cond for v in x["s"]["numbers"]]
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {"system": name, "questions": len(cond),
            "hit@1": pct(sum(x["s"]["hit1"] for x in ans), len(ans)),
            "hit@3": pct(sum(x["s"]["hit3"] for x in ans), len(ans)),
            "cited expected page": pct(sum(x["s"]["page_hit"] for x in ans), len(ans)),
            "citation validity": pct(sum(cites), len(cites)), "citations": len(cites),
            "number accuracy": pct(sum(nums), len(nums)), "numbers": len(nums),
            "abstention accuracy": pct(sum(x["s"]["abstain_ok"] for x in cond), len(cond)),
            "median latency s": statistics.median(x["r"]["latency_s"] for x in cond) if cond else None}


def summarise_drugs(name: str, rows: list[dict]) -> dict | None:
    d = [x for x in rows if x["q"].get("kind") == "drug"]
    if not d:
        return None
    prec = [v for x in d for v in x["s"]["precision"]]
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {"system": name, "questions": len(d),
            "precision (cited page mentions the drug)": pct(sum(prec), len(prec)),
            "cited pages": len(prec),
            "recall of expected pages": pct(sum(x["s"]["recall_hits"] for x in d),
                                            sum(x["s"]["recall_total"] for x in d)),
            "citation validity": pct(sum(v for x in d for v in x["s"]["citations"]),
                                     sum(len(x["s"]["citations"]) for x in d)),
            "answered": sum(not x["s"]["abstained"] for x in d),
            "median latency s": statistics.median(x["r"]["latency_s"] for x in d)}


def run(questions: list[dict], runners: dict, partial_out: Path | None = None) -> dict:
    results = {name: [] for name in runners}
    for q in questions:
        line = [f"{q['id']:4} {q.get('kind', '')[:28]:28}"]
        for name, fn in runners.items():
            try:
                r = fn(q["question"])
            except llm.SpendLimit as e:
                if partial_out is not None:      # keep what ran; mark it incomplete
                    partial_out.with_suffix(".PARTIAL.json").write_text(json.dumps(
                        {"incomplete": str(e), "results": results}, indent=1,
                        ensure_ascii=False, default=str))
                sys.exit(f"STOP: {e}")
            s = score(q, r)
            results[name].append({"q": q, "r": r, "s": s})
            if q.get("kind") == "drug":
                ok = f"prec {sum(s['precision'])}/{len(s['precision'])} rec {s['recall_hits']}/{s['recall_total']}"
            else:
                ok = "hit" if s["hit1"] or (not q["expected"] and s["abstain_ok"]) else "MISS"
            line.append(f"{name} {ok}")
        print(" | ".join(line), flush=True)
    return results
