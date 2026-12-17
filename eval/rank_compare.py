"""Ranking-only comparison on the development questions (no answer generation).

For each condition question: the vector-only document ranking (the baseline's), and the
hybrid ranking with each graph step switched on or off, so a step that makes results
worse can be found and removed. Question parsing and embeddings come from the cache.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
import hybrid  # noqa: E402
import llm  # noqa: E402
import qa  # noqa: E402
from metrics import load_questions  # noqa: E402

FILES = ["phase4_questions.jsonl", "round1_heldout_questions.jsonl", "round2_heldout_questions.jsonl"]


def dev_questions() -> list[dict]:
    out = []
    for f in FILES:
        for q in load_questions(ROOT / "eval" / f):
            if q.get("kind") != "drug" and q["expected"]:
                out.append({**q, "set": f.split("_")[0]})
    return out


def variants(question, q, vec):
    """Rankings under several settings, computed from one retrieval."""
    vrows = hybrid.vector_statements(vec)
    vdocs = list(dict.fromkeys(r["doc"] for r in vrows))
    links = hybrid.graph_links(question, q, vec)
    gdocs = [g["doc"] for g in (qa.choose_documents(links, q)[1] if links else [])]
    meta = hybrid.documents(list(dict.fromkeys(vdocs + gdocs)))
    q_text = question + " " + " ".join(q.conditions)

    def rank(w_graph, use_pop, use_qual):
        out = []
        for d in dict.fromkeys(vdocs + gdocs):
            if d not in meta:
                continue
            s = (1 / (61 + vdocs.index(d)) if d in vdocs else 0) + \
                (w_graph / (61 + gdocs.index(d)) if d in gdocs else 0)
            m = meta[d]
            if use_pop and (q.population, m["population"]) in hybrid.POP_CLASH:
                s *= 0.5
            if use_qual and hybrid.conflict(q_text, m["title"] + " " + " ".join(m["primary"])):
                s *= 0.5
            out.append((s, -(vdocs.index(d) if d in vdocs else 99), d))
        return [d for *_, d in sorted(out, reverse=True)]
    return {"vector-only": vdocs,
            "graph RRF only (w=1)": rank(1.0, False, False),
            "RRF w=1 + population": rank(1.0, True, False),
            "RRF w=1 + qualifiers": rank(1.0, False, True),
            "hybrid: RRF w=1 + population + qualifiers": rank(1.0, True, True),
            "hybrid: RRF w=0.5 + population + qualifiers": rank(0.5, True, True),
            "vector + population + qualifiers (no RRF)": rank(0.0, True, True)}


def main() -> None:
    qs = dev_questions()
    tally, misses = {}, {}
    for q in qs:
        u, _ = llm.generate_json("understand", qa.UNDERSTAND, f"Question: {q['question']}",
                                 qa.Understanding, qa.UNDERSTAND_VERSION, max_out_tokens=1500)
        vec = llm.embed([q["question"]], "RETRIEVAL_QUERY")[0]
        exp = {d for d, _ in q["expected"]}
        for name, ranked in variants(q["question"], u, vec).items():
            t = tally.setdefault(name, [0, 0])
            t[0] += ranked[:1] and ranked[0] in exp
            t[1] += bool(set(ranked[:3]) & exp)
            if not (ranked[:1] and ranked[0] in exp):
                misses.setdefault(name, []).append(q["id"] + ("" if q["set"] == "phase4" else f"@{q['set']}"))
    n = len(qs)
    print(f"{n} development condition questions with an expected guideline\n")
    print(f"{'ranking':48} {'hit@1':>7} {'hit@3':>7}")
    for name, (h1, h3) in tally.items():
        print(f"{name:48} {100 * h1 / n:6.1f}% {100 * h3 / n:6.1f}%   misses@1: {misses.get(name, [])}")
    print(f"\nspend so far this round ${llm.LEDGER.spent:.4f}")


if __name__ == "__main__":
    main()
