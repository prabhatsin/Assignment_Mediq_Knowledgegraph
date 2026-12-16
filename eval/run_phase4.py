"""Run the 15 Phase 4 test questions; expected documents and pages come from the PDFs."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import llm  # noqa: E402
import qa  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
QS = [json.loads(l) for l in (ROOT / "eval" / "phase4_questions.jsonl").open()]
OUT = ROOT / "eval" / "phase4_results.jsonl"


def judge(q: dict, r: dict) -> tuple[bool, str]:
    if not q["expected"]:
        return r["abstained"], "abstained" if r["abstained"] else "answered (should abstain)"
    if r["abstained"]:
        return False, f"abstained: {r.get('reason')}"
    got = r["guidelines"][0]["doc_id"]
    exp = dict((d, set(p)) for d, p in q["expected"])
    if got not in exp:
        return False, f"wrong guideline {got}"
    pages = {c["page"] for c in r["citations"] if c["doc_id"] == got}
    return True, "page ok" if pages & exp[got] else f"guideline ok, cited p{sorted(pages)} not p{sorted(exp[got])}"


def main() -> None:
    spend0 = llm.LEDGER.spent
    rows = []
    for q in QS:
        t = time.time()
        try:
            r = qa.ask(q["question"])
        except llm.SpendLimit as e:
            print("STOP:", e)
            break
        ok, note = judge(q, r)
        r.pop("evidence", None)
        rows.append({**q, "ok": ok, "note": note, "result": r,
                     "latency_s": round(time.time() - t, 1)})
        g = r["guidelines"][0]["title"] if r["guidelines"] and not r["abstained"] else "-"
        print(f"{q['id']:3} {'OK ' if ok else 'BAD'} {g[:40]:40} {note} ({rows[-1]['latency_s']}s)",
              flush=True)
    OUT.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
    print(f"\n{sum(x['ok'] for x in rows)}/{len(rows)} correct; Phase 4 spend this run "
          f"${llm.LEDGER.spent - spend0:.4f}, total ${llm.LEDGER.spent:.4f}")


if __name__ == "__main__":
    main()
