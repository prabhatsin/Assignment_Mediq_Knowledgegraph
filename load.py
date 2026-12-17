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
from download import encode_url
from normalize import Merger, base_key, discriminators, is_abbreviation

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


# Words that say what kind of document it is, not what it is about.
GENERIC = {"guideline", "guidelines", "management", "consensus", "document", "for", "of", "the",
           "in", "and", "icmr", "national", "diagnosis", "diagnostic", "treatment",
           "standard", "workflow", "approach", "to", "on", "with", "part", "a", "b", "all",
           "evidence", "based", "use", "image", "guided", "surgical", "s", "stw", "chapter",
           "section", "introduction", "or", "its", "an"}
AGE_WORDS = {"adult", "adults", "child", "children", "paediatric", "pediatric", "neonatal",
             "neonate", "neonates", "newborn", "infant", "infants", "adolescent", "in"}
CHILD_SPECIALTIES = {"Paediatrics", "Neonatology", "Pediatric Cardiology", "Paediatric Surgery",
                     "Paediatric Tuberculosis"}
# Guidelines whose title does not name the condition they are about.
TITLE_TOPIC = {
    "gl-consensus-and-evidence-based-inosa-guidelines-2014": "obstructive sleep apnea",
    "gl-index-tb-guidelines": "extrapulmonary tuberculosis",
    "gl-national-treatment-guidelines-antimicrobial-use-2025": "infectious disease syndromes",
    "gl-2017-candida-auris-advisory": "candida auris infection",
}


def core_tokens(text: str) -> list[str]:
    k = re.sub(r"\btype i\b", "type 1", base_key(text))
    k = re.sub(r"\btype ii\b", "type 2", k)
    k = re.sub(r"^\d+(\s\d+)*\s", "", k)           # "7 5 otitis externa" -> numbering
    return [t for t in k.split() if t not in GENERIC and t not in AGE_WORDS
            and not re.fullmatch(r"\d{4}", t)]


def topic_match(topic: list[str], cond_key: str) -> float:
    """Share of the topic's words found in the condition name (0..1); 0 if they
    disagree on a type/stage/acuity qualifier."""
    ct = set(core_tokens(cond_key))
    if not topic or not ct:
        return 0.0
    td, cd = discriminators(" ".join(topic)) - AGE_WORDS, discriminators(cond_key) - AGE_WORDS
    if not td <= cd:
        return 0.0
    if "".join(topic) == "".join(core_tokens(cond_key)):      # post partum = postpartum
        return 1.0
    same = lambda a, b: a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)))  # noqa: E731
    recall = sum(any(same(t, c) for c in ct) for t in set(topic)) / len(set(topic))
    precision = sum(any(same(c, t) for t in topic) for c in ct) / len(ct)
    # recall gates (the title's words must be there); F1 ranks, so "Type 1 diabetes"
    # beats "Complications associated with type 1 diabetes" for a T1DM guideline
    return 0.0 if recall < 0.67 else 2 * recall * precision / (recall + precision)


def title_topics(title: str) -> list[list[str]]:
    """The whole title, plus each part of 'X and Y' / 'X & Y' / 'X/Y' titles."""
    parts = re.split(r"\s+(?:and|&)\s+|/", title, flags=re.I)
    out = [core_tokens(title)] + ([core_tokens(p) for p in parts] if len(parts) > 1 else [])
    return [t for t in out if t]


def doc_population(d: dict) -> str:
    words = set(base_key(d["title"]).split())
    if re.search(r"antenatal|post ?partum|pregnan|\bpph\b", d["title"], re.I):
        return "pregnant"
    if d["specialty"] in CHILD_SPECIALTIES or words & {"child", "children", "paediatric",
                                                       "pediatric", "neonatal", "newborn"}:
        return "child"
    if "adult" in words or "adults" in words or d["specialty"].startswith("Adult"):
        return "adult"
    return "any"


NUMBERED_HEADING = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){1,3})\.?\s+([A-Z][^\n]{2,90}?)\s*$")


def pdf_headings(doc: dict, page_no: int) -> list[str]:
    """Numbered headings printed on a guideline page ('18.5 Antibiotic Associated
    Diarrhoea'), from the PDF text layer; short lines only, so sentences are skipped."""
    import pymupdf
    with pymupdf.open(ROOT / doc["file"]) as pdf:
        lines = pdf[page_no - 1].get_text().splitlines()
    out = []
    for line in lines:
        m = NUMBERED_HEADING.match(line)
        if m and len(m.group(2).split()) <= 10 and not re.search(r"\d{4}|doi|pmid", line, re.I):
            out.append(f"{m.group(1)} {m.group(2).strip()}")
    return out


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
        self.names: dict[str, set[str]] = defaultdict(set)     # condition -> names + listed aliases
        self.used: dict[str, set[str]] = defaultdict(set)      # condition -> names actually used

    def node(self, label: str, nid: str, **props) -> str:
        cur = self.nodes[label].setdefault(nid, {"id": nid})
        for k, v in props.items():
            if v is not None and k not in cur:
                cur[k] = v
        return nid

    def rel(self, a_label, a, rtype, b_label, b, prov: dict | None = None) -> None:
        sid = (prov or {}).get("statement_id", "")
        props = {k: v for k, v in (prov or {}).items() if v is not None}
        self.rels.setdefault((a_label, a, rtype, b_label, b, sid),
                             {"a": a, "b": b, "sid": sid, "props": props})


def build(records: list[dict], docs: dict, pages: dict) -> tuple[Graph, Merger]:
    g, m = Graph(), Merger()
    for r in records:                       # page-printed abbreviations first
        m.learn_aliases(r["conditions"])

    # Only what has been extracted: a Document needs at least one page with statements,
    # and a Page needs at least one statement. No empty Document or Page nodes.
    records = [r for r in records if r["statements"]]
    loaded = {r["doc_id"] for r in records}
    for doc_id in sorted(loaded):
        d = docs[doc_id]
        g.node("Document", doc_id, title=d["title"], type=d["type"], year=d["year"],
               status=d["status"], url=encode_url(d["url"]),           # official URL, encoded publisher=d.get("publisher", "ICMR"),
               specialty=d["specialty"])
        g.node("Specialty", "spec:" + slug(d["specialty"]), name=d["specialty"])
        g.rel("Document", doc_id, "IN_SPECIALTY", "Specialty", "spec:" + slug(d["specialty"]))
        for old in d["supersedes"]:
            if old in loaded:               # superseded editions are not extracted
                g.rel("Document", doc_id, "SUPERSEDES", "Document", old)
    for r in records:
        d, p = docs[r["doc_id"]], pages[(r["doc_id"], r["page"])]
        pid = f"{r['doc_id']}:p{r['page']}"
        g.node("Page", pid, doc_id=r["doc_id"], number=r["page"],
               url=f"{encode_url(d['url'])}#page={r['page']}", has_text=p["has_text"])
        g.rel("Document", r["doc_id"], "HAS_PAGE", "Page", pid)
    for v in POPULATIONS:
        g.node("Population", f"pop:{v}", name=v)
    for v in CARE_LEVELS:
        g.node("CareLevel", f"care:{v}", name=v)

    covers = defaultdict(Counter)
    headings: dict[str, set[str]] = defaultdict(set)
    last_section: dict[str, str] = {}
    for r in sorted(records, key=lambda r: (r["doc_id"], r["page"])):
        d = docs[r["doc_id"]]
        pid = f"{r['doc_id']}:p{r['page']}"
        printed = pdf_headings(d, r["page"]) if d["type"] == "guideline" else []
        headings[r["doc_id"]].update(printed)
        # a heading printed on the page beats one carried over from the previous page
        heading = r["section_heading"] or (printed[0] if printed else None) or \
            last_section.get(r["doc_id"]) or d["title"]
        last_section[r["doc_id"]] = heading
        sec = f"{r['doc_id']}:sec:{slug(heading)}"
        g.node("Section", sec, title=heading, doc_id=r["doc_id"])
        headings[r["doc_id"]].add(heading)
        g.rel("Document", r["doc_id"], "HAS_SECTION", "Section", sec)

        page_conds = []
        for c in r["conditions"]:
            ck = m.key("Condition", c["name"])
            cid = f"cond:{ck}"
            g.node("Condition", cid, name=c["name"].strip(), icd_code=c.get("icd_code"))
            g.names[cid].update([c["name"].strip(), *[a.strip() for a in c.get("aliases", [])]])
            g.used[cid].add(c["name"].strip())
            page_conds.append(cid)
            covers[r["doc_id"]][cid] += 0           # a candidate for title/section match
            if c.get("subtype_of"):
                parent = f"cond:{m.key('Condition', c['subtype_of'])}"
                if parent != cid:
                    g.node("Condition", parent, name=c["subtype_of"].strip())
                    g.rel("Condition", cid, "SUBTYPE_OF", "Condition", parent,
                          {"doc_id": r["doc_id"], "page": r["page"], "statement_id": ""})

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
                g.names[cid].add(c.strip())
                g.used[cid].add(c.strip())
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

    # COVERS: what each document is about.
    #   primary=true  the condition is named in the document title (or TITLE_TOPIC)
    #   section=true  the condition is the subject of one of its section headings
    #   otherwise     >= 3 statements are about it (a mention, not grounds to answer)
    for doc_id in loaded:
        d, cnt = docs[doc_id], covers[doc_id]
        title = TITLE_TOPIC.get(doc_id, d["title"].replace("(All)", ""))
        whole = f"cond:{m.key('Condition', re.sub(r'[(][^)]*[)]', '', title))}"
        primary = {whole} if whole in cnt else set()        # title is a known name/alias
        for topic in ([] if primary else title_topics(title)):
            scored = sorted(((topic_match(topic, cid[5:]), cid) for cid in cnt), reverse=True)
            if scored and scored[0][0] >= 0.5:
                primary |= {cid for sc, cid in scored if sc >= scored[0][0] - 0.1}
        # a title naming two conditions ("Anxiety and OCD"): each part that is an
        # abbreviation is matched to the condition it spells out
        parts = re.split(r"\s+(?:and|&)\s+|/", re.sub(r"[(][^)]*[)]", "", title), flags=re.I)
        for part in parts if len(parts) > 1 else []:
            part = part.strip()
            if 1 < len(part) <= 8 and part.isupper():
                primary |= {cid for cid in cnt
                            if any(is_abbreviation(part, n) for n in g.names[cid] | {cid[5:]})}
        if not primary:                       # no extracted condition matches the title:
            name = TITLE_TOPIC.get(doc_id) or re.sub(r"\s*\(all\)\s*", "", d["title"], flags=re.I)
            cid = f"cond:{m.key('Condition', name)}"
            g.node("Condition", cid, name=name, source="document_title")
            g.names[cid].add(name)
            primary = {cid}
        section = set()
        for hd in headings[doc_id]:
            ht = core_tokens(hd)
            if 0 < len(ht) <= 6:
                section |= {cid for cid in cnt if topic_match(ht, cid[5:]) >= 0.8}
        g.nodes["Document"][doc_id].update(
            population=doc_population(d),
            primary_conditions=sorted(g.nodes["Condition"][c]["name"] for c in primary))
        for cid in set(cnt) | primary:
            n = cnt.get(cid, 0)
            if cid in primary or cid in section or n >= 3:
                g.rel("Document", doc_id, "COVERS", "Condition", cid,
                      {"doc_id": doc_id, "statements": n, "primary": cid in primary,
                       "section": cid in section and cid not in primary,
                       "level": "title" if cid in primary else
                                ("section" if cid in section else "mentions")})
    # aliases: everything a page listed (unverified; used only to FIND candidates in
    # full-text search). names: what the guidelines actually call this condition (used
    # to ACCEPT a link). A page once listed "chronic stable angina" as an alias of CAD.
    for cid, names in g.names.items():
        if cid in g.nodes["Condition"]:
            g.nodes["Condition"][cid]["aliases"] = " | ".join(sorted(names))
            g.nodes["Condition"][cid]["names"] = " | ".join(sorted(g.used[cid] or names))

    # no empty nodes: an entity that only appeared in a page's condition list, with no
    # statement or relationship behind it, is not created
    linked = {(k[0], k[1]) for k in g.rels} | {(k[3], k[4]) for k in g.rels}
    for label in ENTITY_LABELS + ["Population", "CareLevel"]:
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
        # Rebuild, don't accumulate: drop every relationship that carries provenance for
        # the documents being loaded (merge rules may have re-keyed their entities), then
        # MERGE them again from this build. Entities left orphaned are removed below.
        docs_loaded = list(g.nodes["Document"])
        s.run("MATCH ()-[r]->() WHERE r.doc_id IN $docs "
              "CALL (r) { DELETE r } IN TRANSACTIONS OF 20000 ROWS", docs=docs_loaded)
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
                      f"SET x += r.props",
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
