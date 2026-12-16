"""Graph health check: totals, nodes per label, relationships per type, orphan
nodes, statements without a page link, duplicate ids, and AuraDB Free limits.

Usage:
  python graph_stats.py            # AuraDB from .env; writes docs/graph_stats.txt
  python graph_stats.py --local    # local test container
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).parent
OUT = ROOT / "docs" / "graph_stats.txt"
TARGET_NODES, AURA_NODES, AURA_RELS = 14_000, 200_000, 400_000


def connect(local: bool):
    load_dotenv(ROOT / ".env")
    if local:
        return GraphDatabase.driver("bolt://localhost:7688", auth=("neo4j", "localtest123")), None
    uri, pw = os.getenv("NEO4J_URI", ""), os.getenv("NEO4J_PASSWORD", "")
    if not uri or "xxxx" in uri or pw in ("", "your-password"):
        sys.exit("NEO4J_URI / NEO4J_PASSWORD in .env are still placeholders")
    user = os.getenv("NEO4J_USERNAME") or os.getenv("NEO4J_USER", "neo4j")
    return GraphDatabase.driver(uri, auth=(user, pw)), os.getenv("NEO4J_DATABASE") or None


def stats(session) -> list[str]:
    one = lambda q: session.run(q).single()[0]          # noqa: E731
    out = []
    w = out.append
    total_n = one("MATCH (n) RETURN count(n)")
    total_r = one("MATCH ()-[r]->() RETURN count(r)")
    w(f"Graph stats  {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC\n")
    w(f"total nodes          {total_n:>9,}   target > {TARGET_NODES:,}: "
      f"{'PASS' if total_n > TARGET_NODES else 'FAIL'}   AuraDB Free cap {AURA_NODES:,}: "
      f"{'OK' if total_n < AURA_NODES else 'OVER'}")
    w(f"total relationships  {total_r:>9,}   AuraDB Free cap {AURA_RELS:,}: "
      f"{'OK' if total_r < AURA_RELS else 'OVER'}\n")

    w("nodes per label")
    for r in session.run("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS c ORDER BY c DESC"):
        w(f"  {r['l']:20} {r['c']:>9,}")
    w("\nrelationships per type")
    for r in session.run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c ORDER BY c DESC"):
        w(f"  {r['t']:20} {r['c']:>9,}")

    orphans = session.run("MATCH (n) WHERE NOT (n)--() "
                          "RETURN labels(n)[0] AS l, count(*) AS c ORDER BY c DESC").data()
    n_orph = sum(r["c"] for r in orphans)
    w(f"\norphan nodes (no relationships)        {n_orph:>6}   target 0: "
      f"{'PASS' if n_orph == 0 else 'FAIL'}")
    for r in orphans:
        w(f"  {r['l']:20} {r['c']:>6}")
    no_page = one("MATCH (s:Statement) WHERE NOT (s)-[:ON_PAGE]->(:Page) RETURN count(s)")
    w(f"statements with no page link           {no_page:>6}   target 0: "
      f"{'PASS' if no_page == 0 else 'FAIL'}")
    dups = one("MATCH (n) WITH labels(n)[0] AS l, n.id AS id, count(*) AS c WHERE c > 1 "
               "RETURN count(*)")
    w(f"duplicate ids                          {dups:>6}   target 0: "
      f"{'PASS' if dups == 0 else 'FAIL'}")
    no_id = one("MATCH (n) WHERE n.id IS NULL RETURN count(n)")
    w(f"nodes without an id                    {no_id:>6}")
    no_prov = one("MATCH ()-[r]->() WHERE type(r) IN ['ABOUT','RECOMMENDS','USES_DRUG',"
                  "'CONTRAINDICATES','APPLIES_TO','AT_LEVEL','HAS_SYMPTOM','HAS_RED_FLAG',"
                  "'INVESTIGATED_BY','REFER_WHEN','MENTIONS','ON_PAGE','HAS_STATEMENT'] "
                  "AND (r.doc_id IS NULL OR r.page IS NULL OR r.statement_id IS NULL "
                  "OR r.statement_id = '') RETURN count(r)")
    w(f"clinical relationships missing doc_id/page/statement_id {no_prov:>4}   target 0: "
      f"{'PASS' if no_prov == 0 else 'FAIL'}")
    review = one("MATCH (s:Statement {needs_review: true}) RETURN count(s)")
    stmts = one("MATCH (s:Statement) RETURN count(s)")
    w(f"statements flagged needs_review        {review:>6} of {stmts:,}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    args = ap.parse_args()
    driver, db = connect(args.local)
    with driver, driver.session(database=db) as s:
        out = stats(s)
    text = "\n".join(out)
    print(text)
    if not args.local:
        OUT.write_text(text + "\n")
        print(f"\nsaved {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
