"""Phase 2 extraction report.

  --run pilot  5 sample pages, number-guard flags, cost, and a projection of node
               count and cost for the full corpus -> docs/pilot_report.md
  --run all    the same per-document table and number-guard summary for the full
               run, with actual (pre-merge) node counts -> docs/extraction_report.md
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from extract import LOW_QUALITY, PRICE_IN, PRICE_OUT

ROOT = Path(__file__).parent
RUNS = ROOT / "data" / "cache" / "extraction"
REPORTS = {"pilot": ROOT / "docs" / "pilot_report.md",
           "all": ROOT / "docs" / "extraction_report.md"}

ENTITY_FIELDS = {"Symptom": "symptoms", "Investigation": "investigations",
                 "Procedure": "procedures", "RedFlag": "red_flags",
                 "ReferralCriterion": "referral_criteria"}


def key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def cost(u: dict) -> float:
    return u.get("in", 0) * PRICE_IN / 1e6 + u.get("out", 0) * PRICE_OUT / 1e6


def nodes_for(rows: list[dict]) -> Counter:
    """Graph nodes these pages would create, deduplicated by normalised name
    (the real synonym merge in Phase 3 can only lower entity counts further)."""
    n = Counter()
    sets = defaultdict(set)
    for r in rows:
        if r["section_heading"]:
            sets["Section"].add((r["doc_id"], key(r["section_heading"])))
        for c in r["conditions"]:
            sets["Condition"].add(key(c["name"]))
        for st in r["statements"]:
            n["Statement"] += 1
            for c in st["conditions"]:
                sets["Condition"].add(key(c))
            for rg in st["regimens"]:
                sets["Drug"].add(key(rg["drug"]))
                sets["Regimen"].add(tuple(key(rg.get(f) or "") for f in
                                          ("drug", "dose", "route", "frequency", "duration",
                                           "population", "indication")))
            for d in st["contraindicated_drugs"]:
                sets["Drug"].add(key(d))
            for label, f in ENTITY_FIELDS.items():
                for v in st[f]:
                    sets[label].add(key(v))
            for p in st["populations"]:
                sets["Population"].add(p)
            for c in st["care_levels"]:
                sets["CareLevel"].add(c)
    for label, s in sets.items():
        n[label] = len(s)
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", choices=list(REPORTS), default="pilot")
    run = ap.parse_args().run
    rows = [json.loads(l) for l in (RUNS / f"{run}.jsonl").open()]
    docs = {d["doc_id"]: d for d in map(json.loads, (ROOT / "manifest.jsonl").open())}
    pclass = [json.loads(l) for l in (ROOT / "data" / "page_class.jsonl").open()]
    pages_q = {(p["doc_id"], p["page"]): p for p in map(json.loads, (ROOT / "data" / "pages.jsonl").open())}
    out: list[str] = []
    w = out.append

    # ---------------------------------------------------------------- per-document summary
    w(f"# Phase 2 {'pilot' if run == 'pilot' else 'full extraction'} report\n")
    w("| document | type | pages | statements | flagged stmts | numbers checked | numbers flagged | in tok | out tok | cost $ |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    by_doc = defaultdict(list)
    for r in rows:
        by_doc[r["doc_id"]].append(r)
    tot = Counter()
    for d, rs in by_doc.items():
        sts = [s for r in rs for s in r["statements"]]
        checks = [c for s in sts for c in s["number_checks"]]
        bad = [c for c in checks if c["status"] in ("missing", "disagree")]
        u = Counter()
        for r in rs:
            u.update(r["usage"])
        c = Counter(pages=len(rs), st=len(sts), flagged=sum(s["needs_review"] for s in sts),
                    nums=len(checks), bad=len(bad), tin=u["in"], tout=u["out"])
        tot.update(c)
        w(f"| {d} | {docs[d]['type']} | {c['pages']} | {c['st']} | {c['flagged']} | {c['nums']} "
          f"| {c['bad']} | {c['tin']:,} | {c['tout']:,} | {cost(u):.2f} |")
    pilot_cost = tot["tin"] * PRICE_IN / 1e6 + tot["tout"] * PRICE_OUT / 1e6
    w(f"| **total** | | {tot['pages']} | {tot['st']} | {tot['flagged']} | {tot['nums']} | "
      f"{tot['bad']} | {tot['tin']:,} | {tot['tout']:,} | **{pilot_cost:.2f}** |\n")

    requests = sum(r["passes"] for r in rows)
    checks = [c for r in rows for s in r["statements"] for c in s["number_checks"]]
    status = Counter(c["status"] for c in checks)
    w("## Number guard\n")
    w(f"- numbers checked: {len(checks)}; by status: {dict(status)}")
    w(f"- **flagged numbers: {tot['bad']} / {len(checks)} = "
      f"{100 * tot['bad'] / max(len(checks), 1):.1f}%**  "
      f"(`split` = number and unit both on the page but apart, e.g. in a table; accepted)")
    w(f"- statements with needs_review: {tot['flagged']} / {tot['st']} = "
      f"{100 * tot['flagged'] / max(tot['st'], 1):.1f}%")
    w(f"- requests: {requests} for {len(rows)} pages "
      f"({sum(r['mode'] == 'image_only' for r in rows)} image-only pages x 2 passes)\n")

    flagged = [(r, s) for r in rows for s in r["statements"] if s["needs_review"]]
    w("### Sample flagged statements\n")
    for r, s in flagged[:12]:
        w(f"- `{s['statement_id']}`: {s['review_reason']}  \n  text: {s['text'][:160]!r}")
    w("")

    if run == "all":
        errs = json.loads((RUNS / "all_errors.json").read_text())
        empty = [r for r in rows if not r["statements"]]
        w("## Coverage\n")
        w(f"- pages extracted: {len(rows)}; failed: {len(errs)}; pages with no statements: "
          f"{len(empty)}")
        for e in errs[:20]:
            w(f"  - failed {e['doc_id']} p{e['page']}: {e['error'][:120]}")
        n = nodes_for(rows)
        fixed = {"Document": sum(1 for d in docs.values() if d["content_available"]
                                 and d["status"] in ("current", "superseded")),
                 "Page": sum(1 for p in pages_q.values() if p["keep"]),
                 "Specialty": len({d["specialty"] for d in docs.values()})}
        counts = {**fixed, **n}
        w("\n## Node counts from the extraction (before synonym merging)\n")
        w("| label | nodes |")
        w("|---|---|")
        for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
            w(f"| {k} | {v:,} |")
        w(f"| **total** | **{sum(counts.values()):,}** |")
        w("\nEntities are deduplicated by normalised name only; Phase 3 synonym merging "
          "lowers Condition/Drug/Symptom/Investigation counts further.")
        REPORTS[run].write_text("\n".join(out) + "\n")
        print("\n".join(l for l in out if not l.startswith("| gl-") and not l.startswith("| stw-")))
        return

    # ---------------------------------------------------------------- 5-page check
    w("## Five pages side by side\n")
    picks = []
    for want in ("stw-v1-cardiology-stemi", "stw-v1-paediatrics-dengue-fever",
                 "gl-guidelines-for-management-of-type-2-diabetes",
                 "gl-national-treatment-guidelines-antimicrobial-use-2025",
                 "gl-breast-cancer"):
        rs = sorted(by_doc.get(want, []), key=lambda r: -len(r["statements"]))
        if rs:
            # the busiest page of the guideline; an image-only page if one exists
            img = [r for r in rs if r["mode"] == "image_only"]
            picks.append(img[0] if img and want.startswith("gl-a") else rs[len(rs) // 3 if want.startswith("gl") else 0])
    for r in picks:
        w(f"### {r['doc_id']} p{r['page']}  ({r['mode']}, text_quality {r['text_quality']})\n")
        w(f"Image: `{r['image']}`\n")
        show = {"section_heading": r["section_heading"], "conditions": r["conditions"],
                "statements": [{k: v for k, v in s.items() if k != "number_checks"}
                               for s in r["statements"][:4]]}
        w(f"{len(r['statements'])} statements; first 4 shown.\n")
        w("```json\n" + json.dumps(show, indent=1, ensure_ascii=False)[:6000] + "\n```\n")

    # ---------------------------------------------------------------- projection
    w("## Projection for the full corpus\n")
    clin = Counter(docs[c["doc_id"]]["type"] for c in pclass
                   if c["clinical"] and docs[c["doc_id"]]["status"] == "current")
    img_pages = Counter(docs[c["doc_id"]]["type"] for c in pclass
                        if c["clinical"] and docs[c["doc_id"]]["status"] == "current"
                        and (not pages_q[(c["doc_id"], c["page"])]["has_text"]
                             or pages_q[(c["doc_id"], c["page"])]["text_quality"] < LOW_QUALITY))
    kept_current = sum(1 for p in pages_q.values() if p["keep"])
    n_docs = sum(1 for d in docs.values() if d["content_available"] and d["status"] in ("current", "superseded"))

    proj, proj_cost, req = Counter(), 0.0, 0
    w("| per clinical page (pilot) | STW | guideline |")
    w("|---|---|---|")
    rates = {}
    for t in ("STW", "guideline"):
        rs = [r for r in rows if docs[r["doc_id"]]["type"] == t]
        n = nodes_for(rs)
        u = Counter()
        for r in rs:
            u.update(r["usage"])
        rates[t] = {k: v / len(rs) for k, v in n.items()}
        rates[t]["_cost"] = cost(u) / sum(r["passes"] for r in rs)
        rates[t]["_pages"] = len(rs)
    for k in ("Statement", "Regimen", "Section", "Condition", "Drug", "Symptom", "Investigation",
              "Procedure", "RedFlag", "ReferralCriterion"):
        w(f"| {k} | {rates['STW'].get(k, 0):.1f} | {rates['guideline'].get(k, 0):.1f} |")
    w(f"| cost per request $ | {rates['STW']['_cost']:.3f} | {rates['guideline']['_cost']:.3f} |\n")

    for t in ("STW", "guideline"):
        for k, v in rates[t].items():
            if not k.startswith("_") and k not in ("Population", "CareLevel"):
                proj[k] += v * clin[t]
        req_t = clin[t] + img_pages[t]
        req += req_t
        proj_cost += req_t * rates[t]["_cost"]
    fixed = {"Document": n_docs, "Page": kept_current, "Population": 7, "CareLevel": 4,
             "Specialty": len({d["specialty"] for d in docs.values()})}
    # Entities repeat across documents (the same drug in many guidelines), so the linear
    # projection is an upper bound for entity labels; Statement/Regimen/Section scale linearly.
    linear = {"Statement", "Regimen", "Section"}
    lower = sum(fixed.values()) + sum(v for k, v in proj.items() if k in linear)
    upper = lower + sum(v for k, v in proj.items() if k not in linear)
    w("| label | projected nodes |")
    w("|---|---|")
    for k, v in {**fixed, **{k: round(v) for k, v in proj.items()}}.items():
        w(f"| {k} | {v:,} |")
    w(f"\n- clinical pages to extract: STW {clin['STW']}, guideline {clin['guideline']}; "
      f"image-only pages (2 passes): {sum(img_pages.values())}")
    w(f"- **requests for the full corpus: {req:,}**")
    w(f"- **projected nodes: {lower:,.0f} (documents, pages, sections, statements, regimens "
      f"only) to {upper:,.0f} (plus entities, if none repeated across documents)**; "
      f"target > 14,000; AuraDB Free cap 200,000")
    w(f"- **projected extraction cost: ${proj_cost:,.0f}** at standard pricing "
      f"(${PRICE_IN}/1M in, ${PRICE_OUT}/1M out incl. thinking); Batch API halves it "
      f"(~${proj_cost / 2:,.0f}); the pilot pages are cached and not re-billed")
    REPORTS[run].write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
