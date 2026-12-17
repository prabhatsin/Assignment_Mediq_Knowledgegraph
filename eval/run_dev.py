"""Development set: all questions used so far (dev 15 + round-1 held-out 25), system only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
import llm  # noqa: E402
from metrics import load_questions, run, summarise, system  # noqa: E402

qs = []
for f in ("phase4_questions.jsonl", "round1_heldout_questions.jsonl"):
    for q in load_questions(ROOT / "eval" / f):
        q["id"] = q["id"] if f.startswith("phase4") else f"R1-{q['id']}"
        qs.append(q)
spend0 = llm.LEDGER.spent
results = run(qs, {"system": system})
summary = summarise("system", results["system"])
(ROOT / "eval" / "dev_results.json").write_text(json.dumps(
    {"summary": summary, "results": results}, indent=1, ensure_ascii=False, default=str))
print(json.dumps(summary, indent=1))
print(f"dev spend ${llm.LEDGER.spent - spend0:.4f}; round total ${llm.LEDGER.spent:.4f}")
