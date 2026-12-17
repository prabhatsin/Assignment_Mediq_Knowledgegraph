"""Dose-unit plausibility. Source text is never corrected; a suspicious dose is shown
as printed with a warning.

  unit_issue("15 mcg/g/min") -> "implausible unit 'ug/g/min' (dose per gram)"
  unit_issue("325")          -> "missing unit"

python dose_check.py   lists every flagged Regimen dose in the extracted corpus
                       -> docs/dose_flags.tsv (no API calls)
"""

from __future__ import annotations

import re

from extract import NUM, norm_ws

MASS = {"mg", "ug", "ng", "g", "kg"}
UNITS = MASS | {"ml", "l", "dl", "iu", "u", "unit", "units", "mmol", "meq", "mosm", "%",
                "h", "min", "s", "d", "wk", "mo", "y", "m2", "dose", "doses", "tab", "tabs",
                "tablet", "tablets", "cap", "caps", "capsule", "drop", "drops", "puff", "puffs",
                "sachet", "sachets", "vial", "vials", "amp", "ampoule", "cc", "gy", "cgy",
                "spray", "sprays", "application", "applications", "patch", "lakh", "million",
                "x", "times", "hourly", "daily", "od", "bd", "tds", "qid", "injection", "kgbw",
                "cm2", "age"}
# a number that is part of a ratio (1:10000) or a combination (875/125 mg) is skipped
DOSE = re.compile(rf"(?<![a-z\d.:/+])({NUM})(?![\d.]*\s*[:/+]\s*\d)(?:\s*-\s*{NUM})?"
                  rf"\s*([a-z%][a-z0-9%]*(?:\s*/\s*[a-z0-9%]+)*)?")
WARN = {"implausible": "Unit appears to be a misprint in the source; verify before use.",
        "missing": "Unit not stated in the source; verify before use."}


def unit_issues(text: str, require_unit: bool = False) -> list[tuple[str, str]]:
    """(kind, detail) for each suspicious dose in `text`. kind is implausible|missing."""
    out = []
    text = re.sub(r"(?<=\d),(?=\d)", "", text or "")       # 12,00,000 (lakh) -> 1200000
    for m in DOSE.finditer(norm_ws(text)):
        num, unit = m.group(1), (m.group(2) or "").replace(" ", "")
        before = norm_ws(text)[:m.start()].split()[-1:]
        if before and before[0] in {"d", "day", "wk", "week", "step", "type", "stage", "grade",
                                    "class", "level", "phase", "cycle", "dose", "no", "number"}:
            continue                                   # "day 1", "type 2": not a dose
        if not unit:
            if require_unit and float(num) > 0:
                out.append(("missing", f"'{m.group(0).strip()}' has no unit"))
            continue
        parts = unit.split("/")
        if parts[0] not in UNITS:
            continue                                  # a word, not a unit ("5 days" -> d)
        if len(parts) > 1 and parts[0] in MASS and parts[1] == "g":
            out.append(("implausible", f"'{m.group(0).strip()}': dose per gram ({unit})"))
        elif any(p not in UNITS and not re.fullmatch(r"\d+%?|d\d+", p) for p in parts[1:]):
            out.append(("unusual", f"'{m.group(0).strip()}': unusual unit ({unit})"))
    return out


def main() -> None:
    import load as L
    from pathlib import Path
    records, docs, pages, _ = L.gather()
    g, _ = L.build(records, docs, pages)
    rows = []
    for rid, r in g.nodes["Regimen"].items():
        dose = r.get("dose")
        if dose is None:
            continue
        for kind, detail in unit_issues(dose, require_unit=True):
            sid = next((k[1] for k in g.rels if k[2] == "RECOMMENDS" and k[4] == rid), "")
            rows.append((kind, r["drug"], dose, detail, sid))
    rows.sort()
    out = Path(__file__).parent / "docs" / "dose_flags.tsv"
    out.write_text("kind\tdrug\tdose_as_printed\tissue\tstatement_id\n" +
                   "".join("\t".join(map(str, x)) + "\n" for x in rows))
    n_dose = sum(1 for r in g.nodes["Regimen"].values() if r.get("dose"))
    print(f"{len(g.nodes['Regimen'])} regimens, {n_dose} with a dose; flagged {len(rows)}: "
          f"{sum(x[0] == 'implausible' for x in rows)} implausible, "
          f"{sum(x[0] == 'unusual' for x in rows)} unusual, "
          f"{sum(x[0] == 'missing' for x in rows)} missing unit -> {out.name}")


if __name__ == "__main__":
    main()
