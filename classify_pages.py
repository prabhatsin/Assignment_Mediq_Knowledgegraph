"""Label every kept page clinical or non-clinical before extraction.

Rule-based and deterministic, so it costs no API calls and every decision is
explainable. Non-clinical labels: blank, cover, contents, committee,
front_matter (foreword, messages, preface, acknowledgements), abbreviations,
references. STW pages from individual files are workflow pages by construction.

Pages with no usable text layer cannot be judged from text, so they stay clinical
(the extractor reads them from the image) unless the rendered page is blank.

Outputs data/page_class.jsonl and docs/nonclinical_pages.txt.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).parent
PAGES = ROOT / "data" / "pages.jsonl"
MANIFEST = ROOT / "manifest.jsonl"
OUT = ROOT / "data" / "page_class.jsonl"
LOG = ROOT / "docs" / "nonclinical_pages.txt"

CLINICAL_CUES = re.compile(
    r"\b(dose|dosage|mg|mcg|units?/kg|treat(ment|ed)?|therapy|diagnos\w*|manage\w*|"
    r"patients?|recommend\w*|indicat\w*|contraindicat\w*|symptoms?|signs?|refer\w*|"
    r"investigat\w*|surgery|chemotherapy|radiotherapy|antibiotic\w*|infection|"
    r"regimen|follow[- ]up|screening|prognosis|staging|stage)\b", re.I)
HEAD = {
    # "Index" only as a whole line: "INDEX-TB GUIDELINES" is a running header
    "contents": re.compile(r"^\W*(table of )?contents?\b|^\W*index\W*$", re.I),
    "references": re.compile(r"^\W*(references|bibliography|suggested reading)\b", re.I),
    "abbreviations": re.compile(r"^\W*(list of )?(abbreviations|acronyms)\b", re.I),
    "front_matter": re.compile(
        r"^\W*(foreword|preface|message|acknowledge?ments?|disclaimer|from the desk)\b", re.I),
    "committee": re.compile(
        r"^\W*(expert (group|committee|panel)|list of (contributors|authors|experts)|"
        r"contributors|members|editorial board|advisory (board|committee)|"
        r"steering committee|writing committee|core committee)\b", re.I),
}
REF_LINE = re.compile(r"(et al\.?|\b(19|20)\d{2}\s*[;:,]\s*\d|doi:|\bpmid\b|j\.\s?\w+|lancet|"
                      r"n engl j med|\bvol\.?\s*\d)", re.I)
TOC_LINE = re.compile(r"(\.{3,}|…{2,}|\s{3,})\s*\d{1,3}\s*$")
AUTHOR = re.compile(r"\b[A-Z][a-zA-Z'\-]+ [A-Z]{1,3}(?:[,.]|\s+et al)")
NAME = re.compile(r"\b(dr|prof)\.?\s+[A-Z]", re.I)


def ink(page: pymupdf.Page) -> float:
    """Share of non-white pixels in a small grey render."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(0.2, 0.2), colorspace=pymupdf.csGRAY)
    s = pix.samples
    return sum(b < 200 for b in s) / max(len(s), 1)


def classify(text: str, page_no: int, has_text: bool, quality: float, page) -> tuple[str, str]:
    words = text.split()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    top = " ".join(lines[:4])
    cues = len(CLINICAL_CUES.findall(text))

    if not has_text or quality < 0.85:
        return ("blank", "no text layer and blank render") if ink(page) < 0.005 else \
               ("clinical", "no usable text layer: read from image")
    if len(words) < 12 and cues == 0:
        return ("cover", "title/divider page") if page_no <= 4 else ("blank", f"{len(words)} words")
    for label in ("contents", "references", "abbreviations", "front_matter", "committee"):
        if any(HEAD[label].search(l) for l in lines[:4]):
            # a heading alone is weak when the page is mostly clinical text
            if label in ("front_matter", "committee") and cues >= 15:
                continue
            return label, f"heading: {top[:60]!r}"
    if lines and sum(bool(TOC_LINE.search(l)) for l in lines) / len(lines) > 0.4:
        return "contents", "dotted leaders / trailing page numbers"
    if lines and sum(bool(REF_LINE.search(l)) for l in lines) / len(lines) > 0.3 \
            and len(re.findall(r"et al", text, re.I)) >= 4:
        return "references", "citation-dense page"
    authors, years = len(AUTHOR.findall(text)), len(re.findall(r"\b(19|20)\d{2}\b", text))
    # a page that starts a new numbered section with clinical text after the heading
    # stays clinical even if it opens with the previous section's references
    heads = [m.end() for m in re.finditer(r"(?m)^\s*\d{1,2}(?:\.\d{1,2}){1,3}\.?\s+[A-Z][^\n]{2,90}$", text)]
    if heads and len(CLINICAL_CUES.findall(text[heads[-1]:])) >= 3 and \
            not re.search(r"(?i)^\W*references", text[heads[-1]:].strip()[:30]):
        return "clinical", "new numbered section with clinical text after the heading"
    # pure citation pages only: a page that opens with clinical text and ends with the
    # chapter's references stays clinical
    if authors >= 12 and years >= 12 and authors / max(len(words), 1) > 0.03 \
            and len(AUTHOR.findall(text[:500])) >= 2:
        return "references", f"{authors} author-initial patterns, {years} years"
    if len(NAME.findall(text)) >= 8 and cues < 5:
        return "committee", f"{len(NAME.findall(text))} 'Dr./Prof.' names, {cues} clinical cues"
    if page_no <= 3 and cues < 3 and len(words) < 150:
        return "cover", "early page with no clinical content"
    return "clinical", f"{cues} clinical cues"


def main() -> None:
    docs = {d["doc_id"]: d for d in map(json.loads, MANIFEST.open())}
    pages = [p for p in map(json.loads, PAGES.open()) if p["keep"]]
    by_doc = defaultdict(list)
    for p in pages:
        by_doc[p["doc_id"]].append(p)

    rows, counts = [], Counter()
    for doc_id, ps in by_doc.items():
        d = docs[doc_id]
        with pymupdf.open(ROOT / d["file"]) as pdf:
            for p in ps:
                if d["type"] == "STW":
                    label, why = "clinical", "STW workflow page"
                else:
                    page = pdf[p["page"] - 1]
                    label, why = classify(page.get_text(), p["page"], p["has_text"],
                                          p["text_quality"], page)
                rows.append({"doc_id": doc_id, "page": p["page"], "type": d["type"],
                             "label": label, "clinical": label == "clinical", "why": why})
                counts[(d["type"], label)] += 1

    with OUT.open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with LOG.open("w") as f:
        for r in rows:
            if not r["clinical"]:
                f.write(f"{r['doc_id']}\tp{r['page']}\t{r['label']}\t{r['why']}\n")

    print(f"{'type':10} {'label':14} pages")
    for (t, l), n in sorted(counts.items()):
        print(f"{t:10} {l:14} {n:>5}")
    clin = sum(r["clinical"] for r in rows)
    print(f"\nkept pages {len(rows)}  clinical {clin}  non-clinical {len(rows) - clin}"
          f"  (log: {LOG.relative_to(ROOT)})")


if __name__ == "__main__":
    main()
