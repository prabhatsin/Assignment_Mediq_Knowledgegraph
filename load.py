"""Phase 3: load the extraction cache into Neo4j.

Reads only the disk cache (no API calls): every current clinical page whose
extraction is cached becomes part of the graph; pages extracted later are added by
simply rerunning. Loading is idempotent:
  * every node has a deterministic `id` with a uniqueness constraint, written by MERGE
  * every clinical relationship is MERGEd on (endpoints, statement_id), so each fact
    traces to doc_id + page + statement_id and is never duplicated
  * if a page is re-extracted, its stale statements are removed first

Usage:
  python load.py --dry-run          # build in memory; print node counts per label
  python load.py                    # load into NEO4J_URI from .env (AuraDB)
  python load.py --local            # load into the local test container
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from dotenv import load_dotenv

import extract as E
from normalize import Merger

ROOT = Path(__file__).parent
REVIEW = ROOT / "docs" / "merge_review.tsv"
MERGES = ROOT / "docs" / "merges.tsv"
BATCH = 1000

LABELS = ["Document", "Page", "Section", "Statement", "Condition", "Drug", "Regimen",
          "Symptom", "Investigation", "Procedure", "RedFlag", "ReferralCriterion",
          "Population", "CareLevel", "Specialty"]
ENTITY_FIELDS = {"symptoms": ("Symptom", "HAS_SYMPTOM"),
                 "red_flags": ("RedFlag", "HAS_RED_FLAG"),
                 "investigations": ("Investigation", "INVESTIGATED_BY"),
                 "referral_criteria": ("ReferralCriterion", "REFER_WHEN"),
                 "procedures": ("Procedure", None)}
ENTITY_LABELS = ["Condition", "Drug", "Regimen", "Symptom", "Investigation", "Procedure",
                 "RedFlag", "ReferralCriterion"]
POPULATIONS = ["adult", "child", "adolescent", "neonate", "pregnant", "elderly", "all"]
CARE_LEVELS = ["PHC", "CHC", "district_hospital", "tertiary"]
PREFIX = {"Condition": "cond", "Drug": "drug", "Symptom": "sym", "Investigation": "inv",
          "Procedure": "proc", "RedFlag": "rf", "ReferralCriterion": "ref"}


def slug(s: str, n: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:n].rstrip("-")


def h(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


# ----------------------------------------------------------------------------- build

class Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, dict]] = defaultdict(dict)        # label -> id -> props
        self.rels: dict[tuple, dict] = {}                                # key -> row
        self.page_statements: dict[str, list[str]] = defaultdict(list)   # page id -> stmt ids

    def node(self, label: str, nid: str, **props) -> str:
        cur = self.nodes[label].setdefault(nid, {"id": nid})
        for k, v in props.items():
            if v is not None and k not in cur:
                cur[k] = v
        return nid

    def rel(self, a_label, a, rtype, b_label, b, prov: dict | None = None) -> None:
        sid = (prov or {}).get("statement_id", "")
        self.rels.setdefault((a_label, a, rtype, b_label, b, sid),
                             {"a": a, "b": b, "sid": sid, **(prov or {})})


def build(records: list[dict], docs: dict, pages: dict) -> tuple[Graph, Merger]:
    g, m = Graph(), Merger()
    for r in records:                       # page-printed abbreviations first
        m.learn_aliases(r["conditions"])

    for d in docs.values():
        if not d["content_available"] and d["status"] == "unavailable":
            continue                        # mislinked file: not part of the corpus
        g.node("Document", d["doc_id"], title=d["title"], type=d["type"], year=d["year"],
               status=d["status"], url=d["url"], publisher=d.get("publisher", "ICMR"),
               specialty=d["specialty"], content_available=d["content_available"])
        g.node("Specialty", "spec:" + slug(d["specialty"]), name=d["specialty"])
        g.rel("Document", d["doc_id"], "IN_SPECIALTY", "Specialty", "spec:" + slug(d["specialty"]))
        for old in d["supersedes"]:
            if old in docs and not (docs[old]["status"] == "unavailable"):
                g.rel("Document", d["doc_id"], "SUPERSEDES", "Document", old)
    for p in pages.values():
        d = docs[p["doc_id"]]
        if not p["keep"] or d["status"] != "current":
            continue
        pid = f"{p['doc_id']}:p{p['page']}"
        g.node("Page", pid, doc_id=p["doc_id"], number=p["page"],
               url=f"{d['url']}#page={p['page']}", has_text=p["has_text"])
        g.rel("Document", p["doc_id"], "HAS_PAGE", "Page", pid)
    for v in POPULATIONS:
        g.node("Population", f"pop:{v}", name=v)
    for v in CARE_LEVELS:
        g.node("CareLevel", f"care:{v}", name=v)

    covers = defaultdict(Counter)
    last_section: dict[str, str] = {}
    for r in sorted(records, key=lambda r: (r["doc_id"], r["page"])):
        d = docs[r["doc_id"]]
        pid = f"{r['doc_id']}:p{r['page']}"
        heading = r["section_heading"] or last_section.get(r["doc_id"]) or d["title"]
        last_section[r["doc_id"]] = heading
        sec = f"{r['doc_id']}:sec:{slug(heading)}"
        g.node("Section", sec, title=heading, doc_id=r["doc_id"])
        g.rel("Document", r["doc_id"], "HAS_SECTION", "Section", sec)

        page_conds = []
        for c in r["conditions"]:
            ck = m.key("Condition", c["name"])
            cid = f"cond:{ck}"
            g.node("Condition", cid, name=c["name"].strip(), icd_code=c.get("icd_code"))
            page_conds.append(cid)
            if c.get("subtype_of"):
                parent = f"cond:{m.key('Condition', c['subtype_of'])}"
                if parent != cid:
                    g.node("Condition", parent, name=c["subtype_of"].strip())
                    g.rel("Condition", cid, "SUBTYPE_OF", "Condition", parent,
                          {"doc_id": r["doc_id"], "page": r["page"], "statement_id": ""})
            if d["type"] == "STW":
                covers[r["doc_id"]][cid] += 3     # an STW page is about its conditions

        g.page_statements[pid]                    # pages with no statements still count
        for st in r["statements"]:
            sid = st["statement_id"]
            prov = {"doc_id": r["doc_id"], "page": r["page"], "statement_id": sid}
            g.node("Statement", sid, text=st["text"], verbatim=st["verbatim"], type=st["type"],
                   flow_path=st.get("flow_path"), needs_review=st["needs_review"],
                   review_reason=st.get("review_reason"), doc_id=r["doc_id"], page=r["page"],
                   page_id=pid, doc_status=d["status"], section=heading)
            g.page_statements[pid].append(sid)
            g.rel("Section", sec, "HAS_STATEMENT", "Statement", sid, prov)
            g.rel("Statement", sid, "ON_PAGE", "Page", pid, prov)

            conds = []
            for c in st["conditions"]:
                cid = f"cond:{m.key('Condition', c)}"
                g.node("Condition", cid, name=c.strip())
                conds.append(cid)
            for cid in conds:
                g.rel("Statement", sid, "ABOUT", "Condition", cid, prov)
                covers[r["doc_id"]][cid] += 1
            # condition-level facts need a condition: the statement's, or the page's
            # only condition
            subj = conds or (page_conds if len(page_conds) == 1 else [])

            for rg in st["regimens"]:
                dk = m.key("Drug", rg["drug"])
                did = f"drug:{dk}"
                g.node("Drug", did, name=rg["drug"].strip())
                fields = [rg.get(f) for f in ("dose", "route", "frequency", "duration",
                                              "population", "indication")]
                rid = "reg:" + h(dk, *[(f or "").strip().lower() for f in fields])
                g.node("Regimen", rid, drug=rg["drug"].strip(), dose=rg.get("dose"),
                       route=rg.get("route"), frequency=rg.get("frequency"),
                       duration=rg.get("duration"), population=rg.get("population"),
                       indication=rg.get("indication"), needs_review=st["needs_review"])
                g.rel("Statement", sid, "RECOMMENDS", "Regimen", rid, prov)
                g.rel("Regimen", rid, "USES_DRUG", "Drug", did, prov)
            for drug in st["contraindicated_drugs"]:
                did = f"drug:{m.key('Drug', drug)}"
                g.node("Drug", did, name=drug.strip())
                g.rel("Statement", sid, "CONTRAINDICATES", "Drug", did, prov)
            for field, (label, crel) in ENTITY_FIELDS.items():
                for v in st[field]:
                    eid = f"{PREFIX[label]}:{m.key(label, v)}"
                    g.node(label, eid, name=v.strip())
                    g.rel("Statement", sid, "MENTIONS", label, eid, prov)
                    if crel:
                        for cid in subj:
                            g.rel("Condition", cid, crel, label, eid, prov)
            for v in st["populations"]:
                g.rel("Statement", sid, "APPLIES_TO", "Population", f"pop:{v}", prov)
            for v in st["care_levels"]:
                g.rel("Statement", sid, "AT_LEVEL", "CareLevel", f"care:{v}", prov)

    # COVERS: conditions a document is substantially about (STW page conditions, or
    # >= 3 statements in a guideline)
    for doc_id, cnt in covers.items():
        for cid, n in cnt.items():
            if n >= 3:
                g.rel("Document", doc_id, "COVERS", "Condition", cid,
                      {"doc_id": doc_id, "statements": n})

    # no empty nodes: an entity that only appeared in a page's condition list, with no
    # statement or relationship behind it, is not created
    linked = {(k[0], k[1]) for k in g.rels} | {(k[3], k[4]) for k in g.rels}
    for label in ENTITY_LABELS:
        for nid in [n for n in g.nodes[label] if (label, n) not in linked]:
            del g.nodes[label][nid]

    for label in ("Condition", "Drug"):
        m.near_duplicates(label, {i.split(":", 1)[1] for i in g.nodes[label]})
    return g, m


def gather() -> tuple[list[dict], dict, dict, int]:
    docs, targets = E.load_targets(None)
    pages = {(p["doc_id"], p["page"]): p for p in map(json.loads, E.PAGES.open())}
    records, missing = [], 0
    for t in targets:
        r = E.cached_page(docs[t["doc_id"]], t)
        if r is None:
            missing += 1
        else:
            records.append(r)
    return records, docs, pages, missing


# ----------------------------------------------------------------------------- write

def chunks(xs: list, n: int = BATCH):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def write(g: Graph, driver, database: str | None) -> None:
    with driver.session(database=database) as s:
        for label in LABELS:
            s.run(f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS "
                  f"FOR (n:{label}) REQUIRE n.id IS UNIQUE")
        # re-extracted pages: drop statements that are no longer in the extraction
        rows = [{"pid": p, "ids": ids} for p, ids in g.page_statements.items()]
        for batch in chunks(rows):
            s.run("UNWIND $rows AS r MATCH (st:Statement {page_id: r.pid}) "
                  "WHERE NOT st.id IN r.ids DETACH DELETE st", rows=batch)
        for label in LABELS:
            rows = list(g.nodes[label].values())
            for batch in chunks(rows):
                s.run(f"UNWIND $rows AS r MERGE (n:{label} {{id: r.id}}) SET n += r", rows=batch)
        groups = defaultdict(list)
        for (al, _, rt, bl, _, _), row in g.rels.items():
            groups[(al, rt, bl)].append(row)
        for (al, rt, bl), rows in groups.items():
            for batch in chunks(rows):
                s.run(f"UNWIND $rows AS r MATCH (a:{al} {{id: r.a}}) MATCH (b:{bl} {{id: r.b}}) "
                      f"MERGE (a)-[x:{rt} {{statement_id: r.sid}}]->(b) "
                      f"SET x.doc_id = r.doc_id, x.page = r.page, x.statements = r.statements",
                      rows=batch)
        # entities left without any relationship (e.g. after a page was re-extracted)
        for label in ENTITY_LABELS:
            s.run(f"MATCH (n:{label}) WHERE NOT (n)--() DELETE n")


# ----------------------------------------------------------------------------- main

def counts(g: Graph) -> Counter:
    return Counter({label: len(g.nodes[label]) for label in LABELS})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--local", action="store_true", help="local test container on :7688")
    args = ap.parse_args()

    t0 = time.time()
    records, docs, pages, missing = gather()
    g, m = build(records, docs, pages)
    c = counts(g)
    print(f"{len(records)} extracted pages in the cache ({missing} clinical pages not yet "
          f"extracted); {sum(c.values()):,} nodes, {len(g.rels):,} relationships")
    for label in LABELS:
        print(f"  {label:18} {c[label]:>7,}")
    REVIEW.write_text("label\ta\tb\treason\n" + "".join(
        f"{l}\t{a}\t{b}\t{why}\n" for l, a, b, why in sorted(set(m.review))))
    MERGES.write_text("label\tname\tmerged_into\trule\n" + "".join(
        f"{l}\t{a}\t{b}\t{why}\n" for l, a, b, why in sorted(set(m.merges))))
    print(f"merges applied: {len(set(m.merges))} (docs/merges.tsv); flagged for review, "
          f"not merged: {len(set(m.review))} (docs/merge_review.tsv)")
    if args.dry_run:
        return

    from neo4j import GraphDatabase
    load_dotenv(ROOT / ".env")
    if args.local:
        uri, auth, db = "bolt://localhost:7688", ("neo4j", "localtest123"), None
    else:
        uri = os.getenv("NEO4J_URI", "")
        user = os.getenv("NEO4J_USERNAME") or os.getenv("NEO4J_USER", "neo4j")
        pw = os.getenv("NEO4J_PASSWORD", "")
        if not uri or "xxxx" in uri or pw in ("", "your-password"):
            sys.exit("NEO4J_URI / NEO4J_PASSWORD in .env are still placeholders")
        auth, db = (user, pw), os.getenv("NEO4J_DATABASE") or None
    with GraphDatabase.driver(uri, auth=auth) as driver:
        driver.verify_connectivity()
        write(g, driver, db)
    print(f"loaded into {'local test DB' if args.local else 'AuraDB'} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
