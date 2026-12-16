"""FastAPI service: POST /ask, GET /stats, GET /health."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import llm
import qa

app = FastAPI(title="ICMR Clinical Q&A", version="0.4")


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.post("/ask")
def ask(body: AskIn) -> dict:
    try:
        r = qa.ask(body.question)
    except llm.SpendLimit as e:
        raise HTTPException(503, str(e)) from e
    r.pop("evidence", None)
    return r


@app.get("/stats")
def stats() -> dict:
    with qa.session() as s:
        labels = {r["l"]: r["c"] for r in s.run(
            "MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS c ORDER BY c DESC")}
        rels = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
    return {"nodes": sum(labels.values()), "relationships": rels, "nodes_per_label": labels,
            "phase4_gemini_spend_usd": round(llm.LEDGER.spent, 4)}


@app.get("/health")
def health() -> dict:
    try:
        with qa.session() as s:
            s.run("RETURN 1").consume()
        neo4j = "ok"
    except Exception as e:  # noqa: BLE001 - report, do not crash the health check
        neo4j = f"error: {type(e).__name__}"
    return {"status": "ok" if neo4j == "ok" else "degraded", "neo4j": neo4j,
            "llm_model_configured": bool(llm.LLM_MODEL), "embed_model_configured": bool(llm.EMBED_MODEL),
            "phase4_budget_left_usd": round(llm.PHASE4_LIMIT - llm.LEDGER.spent, 4)}
