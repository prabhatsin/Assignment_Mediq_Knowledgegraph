"""Gemini helpers for Phase 4: JSON generation and embeddings, with a disk cache and
a persistent spend ledger that refuses calls past a limit.

The ledger (data/cache/spend/phase4.json) adds the real cost of every call from
usage_metadata. Before a call, the worst-case cost of that call is checked against
the remaining budget, so a run stops *before* it would cross the limit.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

ROOT = Path(__file__).parent
CACHE = ROOT / "data" / "cache"
load_dotenv(ROOT / ".env")

LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.8-flash")
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-2")
EMBED_DIM = 768
# USD per 1M tokens (ai.google.dev pricing, checked 2026-12-16)
PRICE_IN, PRICE_OUT, PRICE_EMBED = 1.50, 7.50, 0.20
# Current round's cap (round 3: $0.80). Earlier rounds keep their own ledger files.
SPEND_LEDGER = os.getenv("SPEND_LEDGER", "phase4-round3")
PHASE4_LIMIT = float(os.getenv("SPEND_LIMIT_USD", "0.80"))


class SpendLimit(RuntimeError):
    pass


class Ledger:
    def __init__(self, name: str, limit: float):
        self.path = CACHE / "spend" / f"{name}.json"
        self.limit = limit
        self.lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> dict:
        return json.loads(self.path.read_text()) if self.path.exists() else \
            {"spent": 0.0, "calls": 0, "by_kind": {}}

    @property
    def spent(self) -> float:
        return self._read()["spent"]

    def check(self, worst_case: float) -> None:
        with self.lock:
            if self._read()["spent"] + worst_case > self.limit:
                raise SpendLimit(f"Phase 4 Gemini spend would pass ${self.limit:.2f} "
                                 f"(spent ${self._read()['spent']:.4f})")

    def add(self, kind: str, cost: float) -> None:
        with self.lock:
            d = self._read()
            d["spent"] += cost
            d["calls"] += 1
            d["by_kind"][kind] = d["by_kind"].get(kind, 0.0) + cost
            self.path.write_text(json.dumps(d, indent=1))


LEDGER = Ledger(SPEND_LEDGER, PHASE4_LIMIT)
_client = None
_client_lock = threading.Lock()


def client():
    """One shared client. Created under a lock: two threads creating it at once left one
    copy to be garbage-collected and closed while still in use (round-2 crash)."""
    global _client
    with _client_lock:
        if _client is None:
            from google import genai
            _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _client


def _retry(fn):
    from google.genai import errors
    for attempt in range(6):
        try:
            return fn()
        except errors.APIError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise
        time.sleep(min(30, 2 ** attempt) + random.random())


def generate_json(kind: str, system: str, prompt: str, schema: type[BaseModel],
                  version: str, max_out_tokens: int = 4000) -> tuple[BaseModel, dict]:
    """Structured call with LOW thinking. Cached by everything that shapes the output."""
    from google.genai import types
    key = hashlib.sha256(json.dumps([kind, version, LLM_MODEL, system, prompt,
                                     schema.model_json_schema()]).encode()).hexdigest()
    path = CACHE / "qa" / f"{key}.json"
    if path.exists():
        c = json.loads(path.read_text())
        return schema.model_validate(c["result"]), {**c["usage"], "cached": True}
    worst = len(prompt + system) / 3 * PRICE_IN / 1e6 + max_out_tokens * PRICE_OUT / 1e6
    LEDGER.check(worst)
    cfg = types.GenerateContentConfig(
        system_instruction=system, response_mime_type="application/json",
        response_json_schema=schema.model_json_schema(), max_output_tokens=max_out_tokens,
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW))
    r = _retry(lambda: client().models.generate_content(model=LLM_MODEL, contents=prompt,
                                                         config=cfg))
    u = r.usage_metadata
    usage = {"in": u.prompt_token_count or 0,
             "out": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)}
    cost = usage["in"] * PRICE_IN / 1e6 + usage["out"] * PRICE_OUT / 1e6
    LEDGER.add(kind, cost)
    result = schema.model_validate_json(r.text)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"kind": kind, "usage": usage, "cost": cost,
                                "result": result.model_dump()}))
    return result, {**usage, "cost": cost, "cached": False}


def embed(texts: list[str], task: str) -> list[list[float]]:
    """Embeddings (768-d) for many texts; each text is cached by content."""
    from google.genai import types
    out: list[list[float] | None] = [None] * len(texts)
    todo = []
    for i, t in enumerate(texts):
        p = CACHE / "embed" / f"{hashlib.sha256(f'{EMBED_MODEL}|{EMBED_DIM}|{task}|{t}'.encode()).hexdigest()}.json"
        if p.exists():
            out[i] = json.loads(p.read_text())
        else:
            todo.append((i, t, p))
    for b in range(0, len(todo), 100):
        batch = todo[b:b + 100]
        chars = sum(len(t) for _, t, _ in batch)
        LEDGER.check(chars / 2 * PRICE_EMBED / 1e6)          # worst case ~2 chars/token
        # gemini-embedding-2 is multimodal: a list of strings is ONE input (one vector).
        # Each text must be its own Content to get one embedding per text.
        r = _retry(lambda: client().models.embed_content(
            model=EMBED_MODEL, contents=[types.Content(parts=[types.Part(text=t)])
                                         for _, t, _ in batch],
            config=types.EmbedContentConfig(task_type=task, output_dimensionality=EMBED_DIM)))
        if len(r.embeddings) != len(batch):
            raise RuntimeError(f"expected {len(batch)} embeddings, got {len(r.embeddings)}")
        tokens = getattr(getattr(r, "usage_metadata", None), "prompt_token_count", None) \
            or chars / 4
        LEDGER.add("embed", tokens * PRICE_EMBED / 1e6)
        for (i, _, p), e in zip(batch, r.embeddings):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(e.values))
            out[i] = e.values
    return out  # type: ignore[return-value]
