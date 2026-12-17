"""Held-out evaluation: the frozen system vs a vector-only baseline, first run only.

Refuses to run if the retrieval code differs from eval/FROZEN_retrieval.sha256.

Metrics (answerable = questions with an expected document):
  hit@1               top guideline is an expected document (abstaining = miss)
  hit@3               an expected document is in the top 3 ranked guidelines
  citation validity   cited statement exists, is ON_PAGE the cited page, document current
  number accuracy     every number in an answer appears in the raw PDF text of a cited
                      page (checked against the PDF, not the extraction)
  abstention accuracy abstained on not-covered, answered on answerable
  median latency
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

for line in (ROOT / "eval" / "FROZEN_retrieval.sha256").read_text().splitlines():
    digest, name = line.split()
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
        sys.exit(f"retrieval code changed since freeze: {name}")

import pymupdf  # noqa: E402

import llm  # noqa: E402
import qa  # noqa: E402
from extract import page_norm, present, quantities  # noqa: E402

QS = [json.loads(l) for l in (ROOT / "eval" / "heldout_questions.jsonl").open()]
MANIFEST = {d["doc_id"]: d for d in map(json.loads, (ROOT / "manifest.jsonl").open())}


# ----------------------------------------------------------------------------- baseline

def baseline(question: str) -> dict:
    """Vector-only: nearest statements across all current documents -> same answer step."""
    t0 = time.time()
    vec = llm.embed([question], "RETRIEVAL_QUERY")[0]
    with qa.session() as s:
        rows = s.run(
            "CALL db.index.vector.queryNodes('statement_embedding', 12, $v) YIELD node AS s, score "
            "MATCH (s)-[:ON_PAGE]->(:Page)<-[:HAS_PAGE]-(d:Document {status: 'current'}) "
            f"RETURN {qa.STMT}, d.title AS dtitle, d.year AS year, d.url AS url, "
            "d.population AS population, d.type AS dtype, d.publisher AS publisher, score "
            "ORDER BY score DESC", v=vec).data()
    ranked = list(dict.fromkeys(r["doc"] for r in rows))
    docs = [{"doc": d, "title": next(r["dtitle"] for r in rows if r["doc"] == d),
             "year": next(r["year"] for r in rows if r["doc"] == d),
             "population": next(r["population"] for r in rows if r["doc"] == d),
             "url": next(r["url"] for r in rows if r["doc"] == d)} for d in ranked]
    titles = {d["doc"]: d for d in docs}
    ev = [{"eid": f"E{i}", **r, "title": titles[r["doc"]]["title"],
           "year": titles[r["doc"]]["year"], "url": f"{titles[r['doc']]['url']}#page={r['page']}"}
          for i, r in enumerate(rows, 1)]
    q = qa.Understanding(is_clinical_question=True, conditions=[], population="unspecified",
                         intent="general", care_level="unspecified")
    ans, errors, _, _ = qa.answer(question, q, ev, docs[:3])
    out = {"abstained": ans is None, "ranked": ranked[:3], "citations": [], "answer": qa.NOT_COVERED}
    if ans is not None:
        out["answer"], out["citations"] = qa.render(ans, ev)
    out["latency_s"] = round(time.time() - t0, 2)
    return out


def system(question: str) -> dict:
    t0 = time.time()
    r = qa.ask(question)
    return {"abstained": r["abstained"], "answer": r["answer"], "citations": r["citations"],
            "ranked": ([g["doc_id"] for g in r["guidelines"]] if not r["abstained"] else []) +
                      [g["doc_id"] for g in r.get("ranked_guidelines", [])],
            "reason": r.get("reason"), "latency_s": round(time.time() - t0, 2)}


# ----------------------------------------------------------------------------- checks

def page_text(doc: str, page: int) -> str:
    with pymupdf.open(ROOT / MANIFEST[doc]["file"]) as pdf:
        return pdf[page - 1].get_text()


def citation_valid(c: dict) -> bool:
    with qa.session() as s:
        n = s.run("UNWIND $ids AS sid MATCH (st:Statement {id: sid})-[:ON_PAGE]->(p:Page "
                  "{number: $page})<-[:HAS_PAGE]-(d:Document {id: $doc, status: 'current'}) "
                  "RETURN count(st)", ids=c["statement_ids"], page=c["page"], doc=c["doc_id"]).single()[0]
    return n == len(c["statement_ids"])


def answer_numbers(text: str) -> list[tuple[str, str]]:
    body = re.sub(r"\[[^\]]*\]|⚠[^\[]*?(?=\s[A-Z]|$)|Applies to:.*$", " ", text)
    return quantities(body)


def score(q: dict, r: dict) -> dict:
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


def summarise(name: str, rows: list[dict]) -> dict:
    ans = [x for x in rows if x["q"]["expected"]]
    cites = [v for x in rows for v in x["s"]["citations"]]
    nums = [v for x in rows for v in x["s"]["numbers"]]
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {"system": name,
            "hit@1": pct(sum(x["s"]["hit1"] for x in ans), len(ans)),
            "hit@3": pct(sum(x["s"]["hit3"] for x in ans), len(ans)),
            "cited expected page": pct(sum(x["s"]["page_hit"] for x in ans), len(ans)),
            "citation validity": pct(sum(cites), len(cites)), "citations": len(cites),
            "number accuracy": pct(sum(nums), len(nums)), "numbers": len(nums),
            "abstention accuracy": pct(sum(x["s"]["abstain_ok"] for x in rows), len(rows)),
            "median latency s": statistics.median(x["r"]["latency_s"] for x in rows)}


def main() -> None:
    spend0 = llm.LEDGER.spent
    results = {"system": [], "vector-only": []}
    for q in QS:
        for name, fn in (("system", system), ("vector-only", baseline)):
            try:
                r = fn(q["question"])
            except llm.SpendLimit as e:
                sys.exit(f"STOP: {e}")
            results[name].append({"q": q, "r": r, "s": score(q, r)})
        s, b = results["system"][-1]["s"], results["vector-only"][-1]["s"]
        print(f"{q['id']} {q['kind'][:26]:26} system {'hit' if s['hit1'] or (not q['expected'] and s['abstain_ok']) else 'MISS'}"
              f" | baseline {'hit' if b['hit1'] or (not q['expected'] and b['abstain_ok']) else 'MISS'}", flush=True)
    summary = [summarise(n, rows) for n, rows in results.items()]
    (ROOT / "eval" / "heldout_results.json").write_text(json.dumps(
        {"summary": summary, "results": results}, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(summary, indent=1))
    print(f"held-out spend ${llm.LEDGER.spent - spend0:.4f}; round total ${llm.LEDGER.spent:.4f}")


if __name__ == "__main__":
    main()
