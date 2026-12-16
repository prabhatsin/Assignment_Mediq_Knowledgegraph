"""Phase 1: build the ICMR corpus.

Scrapes PDF links from the two official ICMR pages (never hardcoded), downloads
them one at a time (resumable, polite delay), then analyses and deduplicates:

  1. document level  - identical file SHA-256
  2. page level      - identical normalised page text (or rendered image for
                       pages with no text layer)
  3. version level   - near-duplicate pages in older files are marked
                       superseded; whole documents with a newer edition get
                       status=superseded and a `supersedes` link.

Outputs:
  manifest.jsonl          one row per document (committed)
  data/pages.jsonl        one row per page with its dedup decision (committed)
  data/pdfs/              the PDFs (gitignored: all rights reserved)
  docs/phase1_report.txt  the check table

Usage:
  python download.py              # scrape + download + analyse
  python download.py --analyse    # re-analyse already downloaded files only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import pymupdf
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent
PDF_DIR = ROOT / "data" / "pdfs"
MANIFEST = ROOT / "manifest.jsonl"
PAGES = ROOT / "data" / "pages.jsonl"
CANDIDATES = ROOT / "data" / "candidates.json"
REPORT = ROOT / "docs" / "phase1_report.txt"

STW_URL = "https://www.icmr.gov.in/standard-treatment-workflows-stws"
GUIDELINES_URL = "https://www.icmr.gov.in/guidelines"
HEADERS = {"User-Agent": "Mozilla/5.0 (research corpus builder; ICMR clinical QA assignment)"}
DELAY_S = 1.5
MIN_TEXT_CHARS = 40          # below this a page is treated as having no text layer
NEAR_DUP_JACCARD = 0.6       # word-shingle overlap: same topic page, older edition
SAME_PAGE_JACCARD = 0.9      # ...and above this, the same page with extraction noise

VOLUME_YEARS = {"I": 2019, "II": 2022, "III": 2022, "IV": 2024}
VOLUME_NUM = {"I": 1, "II": 2, "III": 3, "IV": 4}

# Guidelines page: (card regex, title regex, specialty). Anything not matched is skipped.
GUIDELINE_RULES = [
    (r"Type 1 Diabetes", r".", "Endocrinology"),
    (r"Type 2 Diabetes", r".", "Endocrinology"),
    (r"Antimicrobial", r"Treatment Guidelines for Antimicrobial Use", "Infectious Diseases"),
    (r"Antimicrobial", r"Carbapenem Resistant", "Infectious Diseases"),
    (r"Antimicrobial", r"Antimicrobial Stewardship", "Infectious Diseases"),
    (r"Antimicrobial", r"Hospital Infection Control", "Infectious Diseases"),
    (r"Antimicrobial", r"Candida Auris Advisory", "Infectious Diseases"),
    (r"INOSA", r"Consensus and Evidence Based INOSA", "Pulmonology"),
    (r"Index TB", r"^Guidelines$", "Tuberculosis"),
    (r"Celiac", r".", "Gastroenterology"),
    (r"Ricket", r"Rickettsial", "Infectious Diseases"),
    (r"Stem Cell", r"Hematopoietic Cell Transplantation", "Haematology"),
    (r"Retinoblastoma", r".", "Oncology"),
    (r"^Cancer$", r"^(?!Cancer Monograph|Cancer Research|Standard Operating).*", "Oncology"),
]

# Editions of the same guideline. The newest edition with real content is current.
EDITION_GROUPS = {
    "antimicrobial-common-syndromes": (r"Treatment Guidelines for Antimicrobial Use", None),
    # 2010 National Guidelines -> 2023 Consensus Document. Same publisher and scope,
    # fully rewritten (median page Jaccard 0.01); the 2023 text does not name 2010.
    "retinoblastoma-management": (r"Retinoblastoma", "same ICMR scope (management of "
                                  "retinoblastoma), rewritten; newer document does not "
                                  "explicitly cite the older one"),
}

# Official documents not linked from the two ICMR pages. The 2022 ICMR antimicrobial
# link is a QR-code placeholder; the current edition is published by NCDC with ICMR.
MANUAL_SOURCES = [
    dict(doc_id="gl-national-treatment-guidelines-antimicrobial-use-2025",
         title="National Treatment Guidelines for Antimicrobial Use in Infectious Disease "
               "Syndromes (Version 2.0)",
         type="guideline", specialty="Infectious Diseases", volume=None, year=2025,
         year_source="title_page (Version 2.0, November 2025)", role="guideline",
         url="https://ncdc.mohfw.gov.in/uploads/pdf/amr17.pdf", publisher="NCDC + ICMR",
         source="manual"),
]


@dataclass
class Doc:
    doc_id: str
    title: str
    type: str                    # STW | guideline
    specialty: str
    volume: str | None
    year: int | None
    year_source: str
    role: str                    # individual | all | volume | guideline
    url: str
    upload_ts: int | None = None
    upload_date: str | None = None
    status: str = "current"      # current | superseded | duplicate | failed
    publisher: str = "ICMR"
    source: str = "scraped"      # scraped | manual
    content_available: bool = True
    supersession_note: str | None = None
    supersedes: list[str] = field(default_factory=list)
    superseded_by: str | None = None
    duplicate_of: str | None = None
    sha256: str | None = None
    bytes: int | None = None
    page_count: int | None = None
    pages_with_text: int | None = None
    page_has_text: list[bool] | None = None
    pages_kept: int | None = None
    file: str | None = None
    error: str | None = None


# ----------------------------------------------------------------------------- helpers

def slug(s: str, n: int = 60) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:n].rstrip("-")


def encode_url(url: str) -> str:
    """Strip and percent-encode a scraped link (some contain spaces)."""
    parts = urlsplit(url.strip())
    return urlunsplit(parts._replace(path=quote(parts.path, safe="/%")))


def upload_ts(url: str) -> int | None:
    m = re.match(r"(\d{10})_", url.rsplit("/", 1)[-1])
    return int(m.group(1)) if m else None


def ts_year(ts: int | None) -> int | None:
    return datetime.fromtimestamp(ts, timezone.utc).year if ts else None


def fetch(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r.text


def row_links(tr) -> list[str]:
    """All distinct PDF links in a table row, view link first."""
    out: list[str] = []
    for a in tr.find_all("a"):
        for attr in ("href", "download"):
            v = (a.get(attr) or "").strip()
            if v.lower().endswith(".pdf") and v not in out:
                out.append(v)
    return out


# ----------------------------------------------------------------------------- scraping

def scrape_stws(html: str) -> list[Doc]:
    main = BeautifulSoup(html, "html.parser").find("main")
    docs: list[Doc] = []
    volume = None
    for el in main.find_all(["h2", "div"]):
        if el.name == "h2" and (m := re.match(r"STWs Volume (\w+)", el.get_text(strip=True))):
            volume = m.group(1)
            link = el.find_parent("div").find("a", href=True)
            docs.append(Doc(
                doc_id=f"stw-vol{VOLUME_NUM[volume]}", title=f"STWs Volume {volume}", type="STW",
                specialty="(full volume)", volume=volume, year=VOLUME_YEARS.get(volume),
                year_source="volume", role="volume", url=link["href"].strip(),
                upload_ts=upload_ts(link["href"])))
        elif el.name == "div" and "card" in (el.get("class") or []):
            specialty = el.select_one(".card-header").get_text(strip=True)
            for tr in el.select("tbody tr"):
                tds = tr.find_all("td")
                links = row_links(tr)
                if len(tds) < 2 or not links:
                    continue
                title = tds[1].get_text(" ", strip=True)
                role = "all" if title.endswith("(All)") else "individual"
                # Newest upload first; any older link in the same row is an older edition.
                links.sort(key=lambda u: upload_ts(u) or 0, reverse=True)
                for i, url in enumerate(links):
                    ts = upload_ts(url)
                    base = f"stw-v{VOLUME_NUM[volume]}-{slug(specialty, 30)}-{slug(title, 50)}"
                    docs.append(Doc(
                        doc_id=base if i == 0 else f"{base}-{ts_year(ts)}-{ts}",
                        title=title, type="STW", specialty=specialty, volume=volume,
                        year=VOLUME_YEARS.get(volume), year_source="volume", role=role,
                        url=url, upload_ts=ts,
                        status="current" if i == 0 else "superseded",
                        superseded_by=base if i else None))
                if len(links) > 1:
                    docs[-len(links)].supersedes = [d.doc_id for d in docs[-len(links) + 1:]]
    return docs


def scrape_guidelines(html: str) -> tuple[list[Doc], list[tuple[str, str, str]]]:
    main = BeautifulSoup(html, "html.parser").find("main")
    kept: list[Doc] = []
    skipped: list[tuple[str, str, str]] = []
    for card in main.select("div.card"):
        hdr = card.select_one(".card-header")
        cname = hdr.get_text(" ", strip=True) if hdr else ""
        for tr in card.select("tbody tr"):
            tds = tr.find_all("td")
            links = row_links(tr)
            if len(tds) < 2 or not links:
                continue
            title = tds[1].get_text(" ", strip=True)
            rule = next((r for r in GUIDELINE_RULES if re.search(r[0], cname, re.I)
                         and re.search(r[1], title, re.I)), None)
            if not rule:
                skipped.append((cname, title, links[0]))
                continue
            if title.lower() == "guidelines":     # Index-TB card row has no real title
                title = cname.replace("Index TB", "Index-TB")
            m = re.search(r"\b(19|20)\d{2}\b", title)
            kept.append(Doc(
                doc_id=f"gl-{slug(title)}", title=title, type="guideline", specialty=rule[2],
                volume=None, year=int(m.group(0)) if m else None,
                year_source="title" if m else "", role="guideline", url=links[0],
                upload_ts=upload_ts(links[0])))
    return kept, skipped


def dedupe_by_url(docs: list[Doc]) -> list[Doc]:
    """The same link listed twice on a page (e.g. Neonatology 'Thermal Care')."""
    seen: dict[str, Doc] = {}
    out = []
    for d in docs:
        key = encode_url(d.url)
        if key in seen:
            continue
        seen[key] = d
        out.append(d)
    # make doc_ids unique (e.g. two 'Retinoblastoma' rows)
    counts = Counter(d.doc_id for d in out)
    seen_ids: Counter = Counter()
    for d in out:
        if counts[d.doc_id] > 1:
            seen_ids[d.doc_id] += 1
            if seen_ids[d.doc_id] > 1:
                d.doc_id = f"{d.doc_id}-{seen_ids[d.doc_id]}"
    return out


def link_editions(docs: list[Doc]) -> None:
    """Chain editions newest -> oldest with SUPERSEDES. The newest edition that has
    real content is current; everything else, placeholders included, is superseded.
    Re-runnable after analysis, once placeholders are known."""
    for pattern, note in EDITION_GROUPS.values():
        members = [d for d in docs if re.search(pattern, d.title, re.I)
                   and d.status in ("current", "superseded")]
        ids = {d.doc_id for d in members}
        members.sort(key=lambda d: d.year or 0, reverse=True)
        current = next((d for d in members if d.content_available), None)
        for d in members:
            d.supersedes = [x for x in d.supersedes if x not in ids]
            d.superseded_by, d.supersession_note = None, None
            d.status = "current" if d is current else "superseded"
        for newer, older in zip(members, members[1:]):
            newer.supersedes.append(older.doc_id)
            older.superseded_by, older.supersession_note = newer.doc_id, note


# ----------------------------------------------------------------------------- download

def download(doc: Doc, session: requests.Session) -> bool:
    """Resumable download into data/pdfs/<doc_id>.pdf. Returns True if a request was made."""
    dest = PDF_DIR / f"{doc.doc_id}.pdf"
    doc.file = str(dest.relative_to(ROOT))
    if dest.exists():
        return False
    part = dest.with_suffix(".pdf.part")
    headers = dict(HEADERS)
    have = part.stat().st_size if part.exists() else 0
    if have:
        headers["Range"] = f"bytes={have}-"
    url = encode_url(doc.url)
    with session.get(url, headers=headers, stream=True, timeout=120) as r:
        if r.status_code == 416:            # already complete
            part.rename(dest)
            return True
        r.raise_for_status()
        mode = "ab" if have and r.status_code == 206 else "wb"
        with open(part, mode) as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    with open(part, "rb") as f:
        if f.read(5) != b"%PDF-":
            part.unlink()
            raise ValueError("response is not a PDF")
    part.rename(dest)
    return True


def download_all(docs: list[Doc]) -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    for i, d in enumerate(docs, 1):
        for attempt in range(3):
            try:
                made_request = download(d, s)
                d.error = None
                if made_request:
                    print(f"[{i}/{len(docs)}] ok   {d.doc_id}", flush=True)
                    time.sleep(DELAY_S)
                break
            except Exception as e:  # noqa: BLE001 - record and move on
                d.error = f"{type(e).__name__}: {e}"
                print(f"[{i}/{len(docs)}] fail {d.doc_id} ({d.error}) attempt {attempt + 1}",
                      flush=True)
                time.sleep(DELAY_S * (attempt + 2))
        if d.error:
            d.status = "failed"


# ----------------------------------------------------------------------------- analysis

FRONT_MATTER = re.compile(
    r"expert group|advisory committee|suggested citation|contributors|chief patron|"
    r"name and affiliated institute|scan to access|editorial board|^introduction|"
    r"introduction goal|goal objectives methodology|p a r t n e r s|coordinating unit")


def norm_text(t: str) -> str:
    t = unicodedata.normalize("NFKC", t).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def shingles(t: str, k: int = 3) -> frozenset[str]:
    w = t.split()
    return frozenset(" ".join(w[i:i + k]) for i in range(max(len(w) - k + 1, 0)))


def text_quality(raw: str) -> float:
    """Share of word tokens that are plain Latin words. Broken font encodings in some
    files produce tokens like '3evere' or 'shouǳƫ'; those pages score low."""
    toks = [t for t in re.findall(r"\S+", unicodedata.normalize("NFKC", raw))
            if sum(c.isalpha() for c in t) >= 3]
    if not toks:
        return 0.0
    ok = sum(bool(re.fullmatch(r"[\W_]*[A-Za-z]+(?:[-'/][A-Za-z]+)*[\W_]*", t)) for t in toks)
    return round(ok / len(toks), 3)


def dhash(page: pymupdf.Page) -> int | None:
    """32x32 difference hash of the rendered page; None for near-blank pages."""
    r = page.rect
    pix = page.get_pixmap(matrix=pymupdf.Matrix(33 / r.width, 32 / r.height),
                          colorspace=pymupdf.csGRAY)
    rows = [pix.samples[y * pix.stride: y * pix.stride + pix.width] for y in range(pix.height)]
    bits = 0
    for row in rows[:32]:
        for x in range(min(len(row), 33) - 1):
            bits = (bits << 1) | (row[x + 1] > row[x])
    return bits if bin(bits).count("1") >= 50 else None


def hamming(a: int, b: int) -> float:
    return bin(a ^ b).count("1") / 1024


def stw_title(text: str) -> str | None:
    m = re.search(r"standard treatment work ?flow stw (.{5,80}?) icd", text)
    return m.group(1).strip() if m else None


def year_from_pdf(pdf: pymupdf.Document) -> tuple[int | None, str]:
    m = re.search(r"(19|20)\d{2}", pdf.metadata.get("creationDate") or "")
    if m:
        return int(m.group(0)), "pdf_metadata"
    years = [int(y) for p in list(pdf)[:4]
             for y in re.findall(r"\b(?:19[89]\d|20[0-2]\d)\b", p.get_text())]
    return (max(years), "text_first_pages") if years else (None, "")


def analyse(docs: list[Doc]) -> list[dict]:
    pages: list[dict] = []
    for d in docs:
        if d.status == "failed" or not d.content_available:
            continue
        data = (ROOT / d.file).read_bytes()
        d.sha256, d.bytes = hashlib.sha256(data).hexdigest(), len(data)
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            d.page_count = pdf.page_count
            if d.year is None:
                d.year, d.year_source = year_from_pdf(pdf)
            flags = []
            for p in pdf:
                raw = p.get_text()
                text = norm_text(raw)
                has_text = len(text) >= MIN_TEXT_CHARS
                img = dhash(p) if d.type == "STW" else None
                if has_text:
                    key = "t:" + hashlib.sha1(text.encode()).hexdigest()
                else:   # no text layer: fingerprint the rendered page instead
                    pix = p.get_pixmap(matrix=pymupdf.Matrix(0.25, 0.25), colorspace="gray")
                    key = "i:" + hashlib.sha1(pix.samples).hexdigest()
                flags.append(has_text)
                pages.append({
                    "doc_id": d.doc_id, "page": p.number + 1, "has_text": has_text,
                    "chars": len(text), "text_quality": text_quality(raw) if has_text else 0.0,
                    "key": key, "_sh": shingles(text) if has_text else frozenset(),
                    "_img": img, "_title": stw_title(text) if d.type == "STW" else None,
                    "_front": d.type == "STW" and d.role != "individual" and (
                        len(text) < 60 or bool(FRONT_MATTER.search(text))
                        or "standard treatment work" not in text)})
            d.page_has_text, d.pages_with_text = flags, sum(flags)
            # A link that serves a different document: none of the title's distinctive
            # words appear in the first pages (ICMR's "Acute Myeloid Leukemia" row serves
            # the BSL-3 laboratory guideline).
            words = {w for w in re.findall(r"[a-z]{5,}", d.title.lower()) if w not in TITLE_STOP}
            head = " ".join(pdf[i].get_text().lower() for i in range(min(6, pdf.page_count)))
            if d.type == "guideline" and words and not any(w in head for w in words):
                first = re.sub(r"\s+", " ", pdf[0].get_text()).strip()[:90]
                d.content_available, d.status = False, "unavailable"
                d.error = f"link serves a different document; page 1 reads: {first!r}"
            # e.g. the 2022 antimicrobial link: one page with a QR code to a web app
            first = pdf[0].get_text().lower()
            if d.page_count <= 2 and "qr code" in first and "scan" in first:
                d.content_available = False
                d.error = "placeholder PDF (QR code only, no guideline text); dropped from corpus"
    return pages


TITLE_STOP = {"guidelines", "guideline", "management", "consensus", "document", "national",
              "treatment", "diagnosis", "standard", "india", "indian", "council", "medical",
              "research", "common", "syndromes", "version", "advisory", "evidence", "based",
              "infectious", "disease", "diseases", "program"}

ROLE_RANK = {"individual": 0, "guideline": 0, "all": 1, "volume": 2}
IMG_DUP_MAX = 0.03   # distinct STW pages are >= 0.30 apart; re-saved copies are ~0.0


def priority(d: Doc) -> tuple:
    """Lower is preferred: current before superseded, individual > (All) > volume, newer first."""
    return (d.status != "current", ROLE_RANK[d.role], -(d.upload_ts or 0))


def dedupe(docs: list[Doc], pages: list[dict]) -> dict:
    by_id = {d.doc_id: d for d in docs}
    stats: dict = {"doc_sha": [], "superseded_from": Counter()}

    # 1. whole-file duplicates
    groups = defaultdict(list)
    for d in docs:
        if d.sha256:
            groups[d.sha256].append(d)
    for g in groups.values():
        if len(g) > 1:
            # Identical multi-page file listed both as a topic and as "(All)": the
            # individual link is serving the combined file, so keep the "(All)" title.
            combined = (g[0].page_count or 0) > 2 and any(d.role == "all" for d in g)
            g.sort(key=lambda d: (d.role != "all" if combined else 0, *priority(d)))
            for dup in g[1:]:
                dup.status, dup.duplicate_of = "duplicate", g[0].doc_id
                stats["doc_sha"].append((dup.doc_id, g[0].doc_id))

    # 2. exact page duplicates (normalised text / image fingerprint)
    live = [p for p in pages if by_id[p["doc_id"]].status in ("current", "superseded")]
    live.sort(key=lambda p: (priority(by_id[p["doc_id"]]), p["doc_id"], p["page"]))
    owner: dict[str, tuple[str, int]] = {}
    for p in live:
        if p["key"] in owner:
            p["keep"], p["duplicate_of"] = False, owner[p["key"]]
            p["reason"] = "exact_text_duplicate"
        else:
            owner[p["key"]] = (p["doc_id"], p["page"])
            p["keep"] = by_id[p["doc_id"]].status == "current"
            p["reason"] = "unique" if p["keep"] else "superseded_document"

    # 3. pages in (All)/volume files that are not byte-identical to a preferred page.
    #    Tried in order; the first signal that fires decides.
    rank = {d.doc_id: ROLE_RANK[d.role] for d in docs}
    preferred = [p for p in live if p.get("keep") and rank[p["doc_id"]] < 2]
    index = defaultdict(set)
    for i, p in enumerate(preferred):
        for s in p["_sh"]:
            index[s].add(i)
    titles = {}
    for d in docs:
        if d.type == "STW" and d.role == "individual" and d.status == "current":
            titles.setdefault(norm_text(d.title), d.doc_id)
    for p in live:
        r = rank[p["doc_id"]]
        if not p.get("keep") or r == 0:
            continue
        # a) covers, contents, section dividers, committee lists: anything in an
        #    (All)/volume file that is not itself a workflow page
        if p["_front"]:
            p["keep"], p["reason"] = False, "front_matter"
            continue
        cands = [q for q in preferred if rank[q["doc_id"]] < r and not q["_front"]]
        # b) same rendered image: same page re-saved, maybe with a broken text layer
        if p["_img"] is not None:
            q = min((q for q in cands if q["_img"] is not None),
                    key=lambda q: hamming(p["_img"], q["_img"]), default=None)
            if q and hamming(p["_img"], q["_img"]) <= IMG_DUP_MAX:
                p["keep"], p["duplicate_of"] = False, (q["doc_id"], q["page"])
                p["reason"], p["img_dist"] = "image_duplicate", hamming(p["_img"], q["_img"])
                continue
        # c) heavy text overlap: an older edition of a page we hold (e.g. 2019 Vol I
        #    cardiology vs the 2026 cardiology update)
        hits = Counter(i for s in p["_sh"] for i in index.get(s, ())
                       if rank[preferred[i]["doc_id"]] < r and not preferred[i]["_front"])
        if hits:
            i, n = hits.most_common(1)[0]
            q = preferred[i]
            jac = n / len(p["_sh"] | q["_sh"])
            if jac >= NEAR_DUP_JACCARD:
                p["keep"], p["duplicate_of"] = False, (q["doc_id"], q["page"])
                p["jaccard"] = round(jac, 3)
                if jac >= SAME_PAGE_JACCARD:
                    p["reason"] = "near_text_duplicate"
                else:
                    p["reason"] = "older_version_text_match"
                    stats["superseded_from"][(p["doc_id"], by_id[q["doc_id"]].specialty)] += 1
                continue
        # d) the STW title printed on the page names a topic we hold individually
        t = p["_title"] and titles.get(norm_text(p["_title"]))
        if t:
            p["keep"], p["duplicate_of"] = False, (t, 1)
            p["reason"] = "older_version_title_match"
            stats["superseded_from"][(p["doc_id"], by_id[t].specialty)] += 1
            continue
    for p in pages:
        p.setdefault("keep", False)
        st = by_id[p["doc_id"]].status
        p.setdefault("reason", "duplicate_document" if st == "duplicate" else f"document_{st}")
    for d in docs:
        d.pages_kept = sum(p["keep"] for p in pages if p["doc_id"] == d.doc_id)
        # Updated STWs supersede the matching pages of the full volume.
        vols = {p["doc_id"] for p in pages if p["reason"].startswith("older_version")
                and p.get("duplicate_of", ("",))[0] == d.doc_id}
        d.supersedes = sorted(set(d.supersedes) | vols)
        if vols and d.type == "STW":    # an update issued after its volume
            d.year, d.year_source = ts_year(d.upload_ts), "upload_timestamp_updated_edition"
    return stats


# ----------------------------------------------------------------------------- report

def report(docs: list[Doc], pages: list[dict], stats: dict, skipped: list) -> str:
    out = []
    w = out.append
    by_spec = defaultdict(lambda: Counter())
    for d in docs:
        c = by_spec[(d.type, d.specialty)]
        c["docs"] += 1
        c[d.status] += 1
        c["pages"] += d.page_count or 0
        c["kept"] += d.pages_kept or 0
        c["text"] += sum(p["has_text"] for p in pages if p["doc_id"] == d.doc_id and p["keep"])
    for c in by_spec.values():
        c["failed"] += c.pop("unavailable", 0)
    w(f"{'type':9} {'specialty':42} {'docs':>4} {'cur':>4} {'sup':>4} {'dup':>4} {'fail':>4}"
      f" {'pages':>6} {'kept':>6} {'kept_txt':>8}")
    tot = Counter()
    for (t, s), c in sorted(by_spec.items()):
        w(f"{t:9} {s[:42]:42} {c['docs']:>4} {c['current']:>4} {c['superseded']:>4}"
          f" {c['duplicate']:>4} {c['failed']:>4} {c['pages']:>6} {c['kept']:>6} {c['text']:>8}")
        tot.update(c)
    w(f"{'TOTAL':52} {tot['docs']:>4} {tot['current']:>4} {tot['superseded']:>4}"
      f" {tot['duplicate']:>4} {tot['failed']:>4} {tot['pages']:>6} {tot['kept']:>6}"
      f" {tot['text']:>8}")

    w("\nDuplicates removed")
    w(f"  whole files with the same SHA-256: {len(stats['doc_sha'])}")
    for x, y in stats["doc_sha"]:
        w(f"    {x}  ==  {y}")
    reasons = Counter(p["reason"] for p in pages)
    labels = {
        "exact_text_duplicate": "pages, identical normalised text (or image when no text)",
        "image_duplicate": f"pages, same rendered image, dHash <= {IMG_DUP_MAX} (broken text layer)",
        "near_text_duplicate": f"pages, text shingle Jaccard >= {SAME_PAGE_JACCARD}",
        "older_version_text_match": f"pages, older edition (Jaccard {NEAR_DUP_JACCARD}-{SAME_PAGE_JACCARD})",
        "older_version_title_match": "pages, older edition (same STW title on page)",
        "front_matter": "pages, front matter in (All)/volume files (cover, contents, committees)",
        "superseded_document": "pages in superseded documents (kept on disk, not searched)",
        "duplicate_document": "pages in whole-file duplicates",
        "document_unavailable": "pages in placeholder files (no guideline content)",
    }
    for k, label in labels.items():
        w(f"  {label:78} {reasons.get(k, 0):>5}")
    w(f"  {'pages kept (unique, current)':78} {reasons.get('unique', 0):>5}")
    kept_by_role = Counter(next(d.role for d in docs if d.doc_id == p["doc_id"])
                           for p in pages if p["keep"])
    w(f"  kept pages by source: {dict(kept_by_role)}")
    for p in pages:
        if p["keep"] and next(d.role for d in docs if d.doc_id == p["doc_id"]) in ("all", "volume"):
            w(f"    gap-fill kept: {p['doc_id']} p{p['page']}  title={p['_title']!r}")

    w("\nOlder-edition pages found inside (All)/volume files, by specialty of the newer file")
    for (src, spec), n in sorted(stats["superseded_from"].items()):
        w(f"  {src:60} -> {spec:30} {n:>3}")

    low_q = [p for p in pages if p["keep"] and p["has_text"] and p["text_quality"] < 0.85]
    w(f"\nKept pages with a garbled text layer (text_quality < 0.85): {len(low_q)}")
    for p in low_q[:30]:
        w(f"  {p['doc_id']} p{p['page']} quality={p['text_quality']}")

    w("\nSuperseded documents")
    for d in docs:
        if d.status == "superseded":
            w(f"  {d.doc_id} ({d.year}, {d.publisher})  superseded by {d.superseded_by}"
              + (f"\n      note: {d.supersession_note}" if d.supersession_note else "")
              + ("" if d.content_available else "\n      placeholder file, dropped from corpus"))
    for d in docs:
        vols = [x for x in d.supersedes if x.startswith("stw-vol")]
        if vols:
            w(f"  {d.doc_id} ({d.year}) supersedes its pages in {', '.join(vols)}")

    no_text = [(d.doc_id, d.page_count - d.pages_with_text) for d in docs
               if d.page_count and d.pages_with_text < d.page_count]
    w(f"\nDocuments with pages lacking a text layer: {len(no_text)}")
    for i, n in no_text:
        w(f"  {i}: {n} page(s)")

    failed = [d for d in docs if d.status == "failed" or not d.content_available]
    w(f"\nFailed or unusable downloads: {len(failed)}")
    for d in failed:
        w(f"  [{d.status}] {d.doc_id}  {d.url}  {d.error}")

    w(f"\nGuidelines-page documents skipped as non-clinical: {len(skipped)}")
    for c, t, _ in skipped:
        w(f"  [{c[:30]}] {t[:90]}")
    return "\n".join(out)


# ----------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyse", action="store_true", help="skip scraping/downloading")
    args = ap.parse_args()

    if args.analyse and CANDIDATES.exists():
        cached = json.loads(CANDIDATES.read_text())
        docs = [Doc(**d) for d in cached["docs"]]
        skipped = [tuple(s) for s in cached["skipped"]]
    else:
        stws = scrape_stws(fetch(STW_URL))
        gls, skipped = scrape_guidelines(fetch(GUIDELINES_URL))
        docs = dedupe_by_url(stws + gls + [Doc(**m) for m in MANUAL_SOURCES])
        link_editions(docs)
        print(f"scraped {len(stws)} STW links, {len(gls)} clinical guideline links "
              f"({len(skipped)} guideline rows skipped); {len(docs)} unique URLs")
        download_all(docs)
        CANDIDATES.parent.mkdir(parents=True, exist_ok=True)
        CANDIDATES.write_text(json.dumps(
            {"docs": [asdict(d) for d in docs], "skipped": skipped}, indent=1))

    for d in docs:   # reset derived fields so --analyse is repeatable
        if d.upload_ts:
            d.upload_date = datetime.fromtimestamp(d.upload_ts, timezone.utc).date().isoformat()
        d.file = d.file or f"data/pdfs/{d.doc_id}.pdf"
        if d.status == "duplicate":
            d.status, d.duplicate_of = ("superseded" if d.superseded_by else "current"), None
        if d.content_available and d.status != "failed" and not (ROOT / d.file).exists():
            d.status, d.error = "failed", d.error or "file missing"

    pages = analyse(docs)
    for d in docs:   # placeholders stay in the manifest as a record, not in the corpus
        if not d.content_available:
            pages = [p for p in pages if p["doc_id"] != d.doc_id]
            (ROOT / d.file).unlink(missing_ok=True)
            d.file, d.page_count, d.pages_kept = None, 0, 0
    link_editions(docs)
    stats = dedupe(docs, pages)

    with open(MANIFEST, "w") as f:
        for d in docs:
            f.write(json.dumps(asdict(d)) + "\n")
    with open(PAGES, "w") as f:
        for p in pages:
            f.write(json.dumps({k: v for k, v in p.items() if not k.startswith("_")}) + "\n")

    # remember post-analysis facts (placeholders, mislinked files) for --analyse reruns
    CANDIDATES.write_text(json.dumps({"docs": [asdict(d) for d in docs], "skipped": skipped},
                                     indent=1))
    text = report(docs, pages, stats, skipped)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    sys.exit(main())
