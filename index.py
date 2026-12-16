"""Phase 4 indexes: embeddings for Statement and Condition nodes, plus vector and
full-text indexes in Neo4j.

  Statement.embedding   768-d, text = "<document title> | <section> | <statement>"
  Condition.embedding   768-d, text = name + aliases
  statement_embedding / condition_embedding   vector indexes (cosine)
  statement_text / condition_name / entity_name   full-text indexes

Rerun-safe: a node is re-embedded only when its embedding text changes
(Statement.embedding_key / Condition.embedding_key hold a hash of that text).

Usage:  python index.py [--local]
"""

from __future__ import annotations

import argparse
import hashlib

import llm
from graph_stats import connect

EMBED_TEXT = {
    "Statement": ("MATCH (s:Statement)-[:ON_PAGE]->(:Page)<-[:HAS_PAGE]-(d:Document) "
                  "RETURN s.id AS id, s.embedding_key AS k, "
                  "d.title + ' | ' + coalesce(s.section, '') + ' | ' + s.text AS text"),
    "Condition": ("MATCH (c:Condition) RETURN c.id AS id, c.embedding_key AS k, "
                  "c.name + coalesce(' | ' + c.aliases, '') AS text"),
}
INDEXES = [
    "CREATE VECTOR INDEX statement_embedding IF NOT EXISTS FOR (s:Statement) ON s.embedding "
    "OPTIONS {indexConfig: {`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}",
    "CREATE VECTOR INDEX condition_embedding IF NOT EXISTS FOR (c:Condition) ON c.embedding "
    "OPTIONS {indexConfig: {`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}",
    "CREATE FULLTEXT INDEX statement_text IF NOT EXISTS FOR (s:Statement) "
    "ON EACH [s.text, s.verbatim, s.section]",
    "CREATE FULLTEXT INDEX condition_name IF NOT EXISTS FOR (c:Condition) ON EACH [c.name, c.aliases]",
    "CREATE FULLTEXT INDEX entity_name IF NOT EXISTS FOR (n:Symptom|RedFlag|Drug) ON EACH [n.name]",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    args = ap.parse_args()
    driver, db = connect(args.local)
    with driver, driver.session(database=db) as s:
        for label, q in EMBED_TEXT.items():
            rows = s.run(q).data()
            todo = [r for r in rows
                    if r["k"] != hashlib.sha1(r["text"].encode()).hexdigest()]
            print(f"{label}: {len(rows)} nodes, {len(todo)} to (re)embed")
            for b in range(0, len(todo), 500):
                batch = todo[b:b + 500]
                vecs = llm.embed([r["text"] for r in batch], "RETRIEVAL_DOCUMENT")
                s.run(f"UNWIND $rows AS r MATCH (n:{label} {{id: r.id}}) "
                      "CALL db.create.setNodeVectorProperty(n, 'embedding', r.vec) "
                      "SET n.embedding_key = r.k",
                      rows=[{"id": r["id"], "vec": v,
                             "k": hashlib.sha1(r["text"].encode()).hexdigest()}
                            for r, v in zip(batch, vecs)])
                print(f"  {min(b + 500, len(todo))}/{len(todo)}  (phase 4 spend "
                      f"${llm.LEDGER.spent:.4f})", flush=True)
        for q in INDEXES:
            s.run(q)
        s.run("CALL db.awaitIndexes(600)")
        for r in s.run("SHOW INDEXES YIELD name, type, state, populationPercent "
                       "WHERE type IN ['VECTOR', 'FULLTEXT'] RETURN *"):
            print(f"  index {r['name']:22} {r['type']:9} {r['state']} {r['populationPercent']}%")
    print(f"phase 4 Gemini spend so far: ${llm.LEDGER.spent:.4f} of ${llm.PHASE4_LIMIT:.2f}")


if __name__ == "__main__":
    main()
