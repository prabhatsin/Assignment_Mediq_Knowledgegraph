"""FastAPI service: POST /ask, GET /stats, GET /health."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import hybrid
import llm
import qa

app = FastAPI(title="ICMR Clinical Q&A", version="3.0")


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


import json
import os
import threading
from datetime import datetime, timezone

STATIC = Path(__file__).parent / "static"
# Total /ask calls allowed per UTC day (all clients together), from .env. The count is
# kept in a small file so a restart does not reset it.
DAILY_LIMIT = int(os.getenv("ASK_DAILY_LIMIT", "200"))
COUNTER = Path(os.getenv("ASK_COUNTER_FILE", str(Path(__file__).parent / "data" / "ask_counter.json")))
_count_lock = threading.Lock()


def daily_quota_left() -> int:
    """Count this call against today's quota; return calls left (negative = over)."""
    today = datetime.now(timezone.utc).date().isoformat()
    with _count_lock:
        try:
            c = json.loads(COUNTER.read_text())
        except (OSError, ValueError):
            c = {}
        n = c.get(today, 0) + 1
        COUNTER.parent.mkdir(parents=True, exist_ok=True)
        COUNTER.write_text(json.dumps({today: n}))
    return DAILY_LIMIT - n
# Whole-answer cache: an identical question (same wording after normalising case and
# spaces) under the same retrieval version is answered from disk, without running
# retrieval or calling Gemini. Lives next to the spend ledger (the volume on Railway).
ANSWER_CACHE = Path(llm.CACHE) / "answers"


def _answer_key(question: str) -> Path:
    import hashlib
    norm = " ".join(question.lower().split())
    return ANSWER_CACHE / (hashlib.sha256(f"{hybrid.VERSION}|{norm}".encode()).hexdigest() + ".json")


RATE = (10, 60.0)                      # at most 10 questions per minute per client IP
_hits: dict[str, deque] = defaultdict(deque)


def rate_limited(ip: str) -> bool:
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > RATE[1]:
        q.popleft()
    if len(q) >= RATE[0]:
        return True
    q.append(now)
    return False


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.post("/ask")
def ask(body: AskIn, request: Request) -> dict:
    if rate_limited(request.client.host if request.client else "unknown"):
        raise HTTPException(429, "Too many questions: limit is 10 per minute.")
    t0 = time.time()
    hit = _answer_key(body.question)
    if hit.exists():                   # cached answers cost nothing: not counted per day
        r = json.loads(hit.read_text())
        r.update(cached=True, latency_ms=round((time.time() - t0) * 1000))
        r["timings_ms"] = {"total": r["latency_ms"], "answer_cache": r["latency_ms"]}
        return r
    if daily_quota_left() < 0:
        raise HTTPException(429, f"Daily question limit ({DAILY_LIMIT}) reached; try again tomorrow (UTC).")
    try:
        r = hybrid.ask(body.question)          # v3: vector-first, graph as second signal
    except llm.SpendLimit as e:
        raise HTTPException(503, str(e)) from e
    r.pop("evidence", None)
    if not r.get("reason", "").startswith("validation failed"):   # keep answers and refusals
        try:
            ANSWER_CACHE.mkdir(parents=True, exist_ok=True)
            hit.write_text(json.dumps(r))
        except OSError:
            pass                       # caching is best effort; never fail the request
    r["cached"] = False
    return r


class StatementsIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=50)


@app.post("/statements")
def statements(body: StatementsIn) -> dict:
    """Read-only lookup for the UI's evidence trail: the section heading, page and
    document of statements an answer cited (ids come from /ask citations)."""
    with qa.session() as s:
        rows = s.run(
            "UNWIND $ids AS sid MATCH (st:Statement {id: sid})-[:ON_PAGE]->(p:Page)"
            "<-[:HAS_PAGE]-(d:Document) "
            "RETURN st.id AS id, st.section AS section, p.number AS page, d.id AS doc_id, "
            "d.title AS document", ids=body.ids).data()
    return {"statements": rows}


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
