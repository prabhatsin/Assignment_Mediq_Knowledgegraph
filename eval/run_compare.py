"""Three-way comparison on all development questions: vector-only, v2.1, v3 hybrid."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
import llm  # noqa: E402
from metrics import (baseline, hybrid_runner, load_questions, run, summarise,  # noqa: E402
                     summarise_drugs, system)

qs = []
for f in ("phase4_questions.jsonl", "round1_heldout_questions.jsonl", "round2_heldout_questions.jsonl"):
    tag = {"phase4": "", "round1": "R1-", "round2": "R2-"}[f.split("_")[0]]
    qs += [{**q, "id": tag + q["id"]} for q in load_questions(ROOT / "eval" / f)]
spend0 = llm.LEDGER.spent
results = run(qs, {"vector-only": baseline, "v2.1": system, "v3 hybrid": hybrid_runner})
summary = [summarise(n, r) for n, r in results.items()]
drugs = [summarise_drugs(n, r) for n, r in results.items()]
(ROOT / "eval" / "dev_compare_v3.json").write_text(json.dumps(
    {"summary": summary, "drug_summary": drugs, "results": results}, indent=1,
    ensure_ascii=False, default=str))
print(json.dumps({"summary": summary, "drug_summary": drugs}, indent=1))
print(f"spend ${llm.LEDGER.spent - spend0:.4f}; round total ${llm.LEDGER.spent:.4f}")
