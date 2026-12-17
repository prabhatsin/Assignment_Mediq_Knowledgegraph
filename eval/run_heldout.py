"""Held-out evaluation, first run only: the frozen system vs the vector-only baseline.

Refuses to run if the retrieval code differs from the freeze manifest.

  python eval/run_heldout.py --questions eval/round2_heldout_questions.jsonl \
      --freeze eval/FROZEN_retrieval_v2.sha256 --out eval/round2_heldout_results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--questions", required=True)
ap.add_argument("--freeze", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--system", choices=["v2", "hybrid"], default="v2",
                help="system under test (v2 = qa.ask, hybrid = v3 hybrid.ask)")
args = ap.parse_args()

for line in (ROOT / args.freeze).read_text().splitlines():
    digest, name = line.split()
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
        sys.exit(f"retrieval code changed since freeze: {name}")
out = ROOT / args.out
if out.exists():
    sys.exit(f"{args.out} exists: held-out sets are run once")

sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
import llm  # noqa: E402
from metrics import (baseline, hybrid_runner, load_questions, run, summarise,  # noqa: E402
                     summarise_drugs, system)

spend0 = llm.LEDGER.spent
sut = {"v2": ("system", system), "hybrid": ("v3 hybrid", hybrid_runner)}[args.system]
# vector-only first: the hybrid's fallback reuses the baseline's (cached) answer
results = run(load_questions(ROOT / args.questions), {"vector-only": baseline, sut[0]: sut[1]},
              partial_out=out)
summary = [summarise(n, rows) for n, rows in results.items()]
drugs = [summarise_drugs(n, rows) for n, rows in results.items()]
out.write_text(json.dumps({"summary": summary, "drug_summary": drugs, "results": results},
                          indent=1, ensure_ascii=False, default=str))
print(json.dumps({"summary": summary, "drug_summary": drugs}, indent=1))
print(f"held-out spend ${llm.LEDGER.spent - spend0:.4f}; round total ${llm.LEDGER.spent:.4f}")
