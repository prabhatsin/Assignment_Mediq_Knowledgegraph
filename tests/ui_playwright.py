"""Browser test of the UI (Playwright, Chromium). Not collected by pytest.

  python tests/ui_playwright.py live  --url http://127.0.0.1:8077   # asks real questions
  python tests/ui_playwright.py mock  --url http://127.0.0.1:8077   # no Gemini calls

live: asks each question once through the UI, records the /ask responses to
      --record, and checks citations, warnings, population split, drug table,
      "not covered" and console errors.
mock: replays recorded responses and mocked failures (rate limit, daily limit,
      spend limit, backend error, network error), checks loading, cancel, empty
      input, Enter, focus, responsive layout at 375 / 768 / 1440, and saves
      screenshots. Makes no /ask call to the backend.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, Route, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
LIVE = [
    ("How is type 1 diabetes managed?", "example"),
    ("How is STEMI managed?", "example"),
    ("How is C. difficile infection treated?", "example"),
    ("How is chickenpox treated?", "example"),
    ("Which conditions is doxycycline recommended for?", "example-drug"),
    ("When should acute kidney injury be referred?", "example"),
    ("What inotrope doses are advised for heart failure in a child?", "misprint"),
    ("What corticosteroid is used for tubercular meningitis?", "adult-child"),
    ("What is the first-line chemotherapy for advanced ovarian cancer?", "not-covered"),
]
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)


def wait_done(page: Page, timeout=90_000) -> None:
    page.wait_for_function(
        "() => !document.getElementById('go').disabled && "
        "(document.querySelector('#result .card') || document.querySelector('#status .notice:not([role=status])') "
        "|| (document.querySelector('#status .notice') && !document.querySelector('#status .progress')))",
        timeout=timeout)


def common_answer_checks(page: Page, label: str) -> None:
    chips = page.locator(".answer-text .chip, table.drug .chip")
    sources = page.locator("ol.sources > li")  # one row per cited page
    n_src = sources.count()
    hrefs = [chips.nth(i).get_attribute("href") or "" for i in range(chips.count())]
    nums = {chips.nth(i).inner_text().strip() for i in range(chips.count())}
    check(f"{label}: citation chips numbered and match Sources",
          n_src > 0 and nums and nums <= {str(i) for i in range(1, n_src + 1)},
          f"{len(nums)} chip numbers, {n_src} sources")
    check(f"{label}: chips open official PDF at a page in a new tab",
          all(re.match(r"^https://(www\.icmr\.gov\.in|ncdc\.mohfw\.gov\.in)/.+\.pdf#page=\d+$", h) for h in hrefs)
          and all(chips.nth(i).get_attribute("target") == "_blank" for i in range(chips.count())),
          hrefs[0] if hrefs else "no chips")


def run_live(url: str, record: Path, replay: bool = False) -> None:
    """replay=True serves /ask from the recorded live responses (no Gemini calls) and
    runs exactly the same checks; /stats and /statements stay live."""
    recorded = json.loads(record.read_text()) if replay else {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def on_response(resp):
            if resp.url.endswith("/ask") and resp.request.method == "POST":
                try:
                    recorded[json.loads(resp.request.post_data)["question"]] = {"status": resp.status, "body": resp.json()}
                except Exception:  # noqa: BLE001
                    pass
        if replay:
            page.route("**/ask", lambda route: route.fulfill(
                status=recorded[json.loads(route.request.post_data)["question"]]["status"],
                content_type="application/json",
                body=json.dumps(recorded[json.loads(route.request.post_data)["question"]]["body"])))
        else:
            page.on("response", on_response)
        page.goto(url)
        page.wait_for_function("() => document.getElementById('counts').textContent.includes('nodes')")
        counts = page.locator("#counts").inner_text()
        check("header counts come from /stats", re.match(r"^[\d,]+ nodes · \d+ documents$", counts), counts)
        examples = [page.locator("ul.examples button").nth(i).inner_text() for i in range(6)]
        check("6 example questions from the design", examples == [q for q, k in LIVE if k.startswith("example")], "")

        for q, kind in LIVE:
            t = time.time()
            if kind.startswith("example"):
                page.get_by_role("button", name=q, exact=True).click()
            else:
                page.fill("#q", q)
                page.press("#q", "Enter")
            wait_done(page)
            page.wait_for_timeout(200)
            secs = time.time() - t
            label = f"[{kind}] {q[:42]}"
            r = recorded.get(q, {}).get("body", {})
            if kind == "not-covered":
                txt = page.locator("#result").inner_text()
                check(f"{label}: shows Not covered", "Not covered in the ICMR documents I have." in txt, f"{secs:.1f}s")
                continue
            ok = page.locator("#result .card").count() == 1 and not r.get("abstained")
            check(f"{label}: answered with citations", ok and bool(r.get("citations")),
                  f"{secs:.1f}s, {len(r.get('citations', []))} citations" + ("" if ok else f", reason: {r.get('reason')}"))
            if not ok:
                continue
            common_answer_checks(page, label)
            if kind == "example-drug":
                check(f"{label}: drug answer as a table", page.locator("table.drug tbody tr").count() > 0,
                      f"{page.locator('table.drug tbody tr').count()} rows")
            else:
                size = page.eval_on_selector(".answer-text", "e => parseFloat(getComputedStyle(e).fontSize)")
                check(f"{label}: answer text about 20px", 19 <= size <= 21, f"{size}px")
                steps = page.locator("ol.steps").first.locator(".step-label").all_inner_texts()
                check(f"{label}: evidence trail with real steps", "Question" in steps and "Guideline" in steps and "PDF page" in steps, " > ".join(steps))
            if kind == "misprint":
                w = page.locator(".warn")
                check(f"{label}: amber misprint warning with icon", w.count() > 0 and "misprint" in w.first.inner_text().lower()
                      and w.first.locator("svg").count() == 1, w.first.inner_text()[:70] if w.count() else "none")
            if kind == "adult-child":
                heads = page.locator(".answer-text h3").all_inner_texts()
                check(f"{label}: adult and child answers separated", "ADULTS" in [h.upper() for h in heads] and "CHILDREN" in [h.upper() for h in heads], ", ".join(heads))
                n_g = len({c["doc_id"] for c in r.get("citations", [])})
                check(f"{label}: one trail per cited guideline", page.locator("ol.steps").count() == n_g,
                      f"{page.locator('ol.steps').count()} trails, {n_g} cited guidelines")
        check(f"{'replay' if replay else 'live'}: zero console errors", not errors, "; ".join(errors)[:200])
        b.close()
    if not replay:
        record.write_text(json.dumps(recorded, indent=1, ensure_ascii=False))
        print(f"recorded {len(recorded)} live responses -> {record}")


def run_mock(url: str, record: Path, shots: Path) -> None:
    rec = json.loads(record.read_text())
    cdiff = rec["How is C. difficile infection treated?"]["body"]
    tbm = rec["What corticosteroid is used for tubercular meningitis?"]["body"]
    shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 1000})
        errors, asks = [], []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        failed: list[str] = []
        page.on("requestfailed", lambda req: failed.append(req.failure or "") if req.url.endswith("/ask") else None)
        mode = {"kind": "answer", "body": cdiff, "hold": False}
        held: list[Route] = []          # requests kept open until the test releases them

        def handler(route: Route):
            asks.append(route.request.post_data)
            k = mode["kind"]
            if mode["hold"]:
                held.append(route)
                return
            if k == "answer":
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(mode["body"]))
            if k == "rate":
                return route.fulfill(status=429, content_type="application/json", body=json.dumps({"detail": "Too many questions: limit is 10 per minute."}))
            if k == "daily":
                return route.fulfill(status=429, content_type="application/json", body=json.dumps({"detail": "Daily question limit (200) reached; try again tomorrow (UTC)."}))
            if k == "spend":
                return route.fulfill(status=503, content_type="application/json", body=json.dumps({"detail": "Phase 4 Gemini spend would pass $0.20"}))
            if k == "error":
                return route.fulfill(status=500, content_type="text/plain", body="Internal Server Error")
            if k == "network":
                return route.abort("failed")
        page.route("**/ask", handler)
        # record every /ask request's AbortSignal, so cancellation can be checked directly
        page.add_init_script("""(() => { const f = window.fetch; window.__askSignals = [];
          window.fetch = (u, o = {}) => { if (String(u).endsWith('/ask') && o.signal) window.__askSignals.push(o.signal);
                                          return f(u, o); }; })();""")
        page.goto(url)
        page.wait_for_function("() => document.getElementById('counts').textContent.includes('nodes')")

        # empty question ignored
        page.fill("#q", "   "); page.press("#q", "Enter"); page.wait_for_timeout(300)
        check("empty question is ignored", not asks and page.locator("#result .card, #status .notice").count() == 0)
        # Enter submits; loading state; button disabled
        mode.update(kind="answer", body=cdiff, hold=True)
        page.fill("#q", "How is C. difficile infection treated?"); page.press("#q", "Enter")
        page.wait_for_selector("#status .progress")
        page.wait_for_timeout(2100)                       # message moves on after ~2 s
        check("loading: calm progress message, button disabled", page.locator("#go").is_disabled()
              and "Finding the answer" in page.locator("#status").inner_text(), page.locator("#status p").inner_text())
        held.pop().fulfill(status=200, content_type="application/json", body=json.dumps(cdiff))
        wait_done(page)
        check("Enter submits and renders the answer", page.locator("#result .card").count() == 1)
        # a new question cancels the old request
        s0 = page.evaluate("() => window.__askSignals.length")
        page.fill("#q", "first question"); page.press("#q", "Enter")
        page.wait_for_selector("#status .progress")
        page.wait_for_timeout(300)
        # while loading, Find answer is disabled (so Enter cannot resubmit); a new question
        # can still start from an example, which must cancel the first request
        page.get_by_role("button", name="How is STEMI managed?", exact=True).click()
        page.wait_for_timeout(500)
        second = held.pop()
        for stale in held:                               # any first request that did reach us
            try:
                stale.fulfill(status=200, content_type="application/json", body=json.dumps(cdiff))
            except Exception:  # noqa: BLE001 - already aborted by the page
                pass
        held.clear()
        second.fulfill(status=200, content_type="application/json", body=json.dumps(tbm))
        wait_done(page)
        page.wait_for_timeout(500)
        heads = [h.upper() for h in page.locator(".answer-text h3").all_inner_texts()]
        aborted = page.evaluate(f"() => window.__askSignals.slice({s0}).map(s => s.aborted)")
        check("new question cancels the old request", aborted == [True, False] and "ADULTS" in heads,
              f"first request aborted={aborted[0] if aborted else None}, second aborted={aborted[1] if len(aborted) > 1 else None}; "
              f"shown: {'second answer' if 'ADULTS' in heads else 'first answer'}")
        mode.update(hold=False)
        # error states
        for kind, expect, retry in [("rate", "Too many questions", False), ("daily", "Daily question limit reached", False),
                                    ("spend", "Service limit reached", False), ("error", "Something went wrong", True),
                                    ("network", "Could not reach the service", True)]:
            mode["kind"] = kind
            page.fill("#q", "How is STEMI managed?"); page.click("#go"); wait_done(page)
            txt = page.locator("#status").inner_text()
            has_retry = page.get_by_role("button", name="Retry").count() == 1
            check(f"state: {kind}", expect in txt and has_retry == retry and not page.locator("#go").is_disabled(),
                  txt.split("\n")[0])
            if retry:
                mode.update(kind="answer", body=cdiff)
                page.get_by_role("button", name="Retry").click(); wait_done(page)
                check(f"state: {kind} -> Retry recovers", page.locator("#result .card").count() == 1)
        # keyboard focus visible
        mode.update(kind="answer", body=cdiff)
        page.focus("#q")
        page.keyboard.press("Tab")                        # -> Find answer
        page.keyboard.press("Tab")                        # -> first example question
        outline = page.evaluate("() => { const e = document.activeElement; const c = getComputedStyle(e); "
                                "return [e.textContent.slice(0, 30), c.outlineStyle, c.outlineWidth, c.outlineColor]; }")
        check("visible keyboard focus (Tab)", outline[1] == "solid" and outline[2] == "3px", ", ".join(outline))
        # responsive layouts + screenshots
        for w in (375, 768, 1440):
            page.set_viewport_size({"width": w, "height": 900})
            mode.update(kind="answer", body=cdiff)
            page.fill("#q", "How is C. difficile infection treated?"); page.click("#go"); wait_done(page)
            page.wait_for_timeout(300)
            overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            tops = page.eval_on_selector_all("ol.steps li", "els => els.map(e => e.getBoundingClientRect().top)")
            vertical = len(tops) > 1 and all(b > a for a, b in zip(tops, tops[1:]))
            container = page.eval_on_selector("main", "e => e.getBoundingClientRect().width")
            check(f"{w}px: no horizontal scroll", overflow <= 0, f"overflow {overflow}px, main {container:.0f}px")
            if w == 375:
                check("375px: evidence trail is vertical", vertical, f"{len(tops)} steps")
            if w == 1440:
                check("1440px: one centred container of max 1200px", container <= 1200,
                      f"{container:.0f}px")
            if w in (375, 1440):
                page.screenshot(path=str(shots / f"answer_{w}px.png"), full_page=True)
        # TB meningitis (adult + child) screenshot at 1440 as a second example
        page.set_viewport_size({"width": 1440, "height": 900})
        mode.update(kind="answer", body=tbm)
        page.fill("#q", "What corticosteroid is used for tubercular meningitis?"); page.click("#go"); wait_done(page)
        page.screenshot(path=str(shots / "adult_child_1440px.png"), full_page=True)
        check("mock: zero console errors", not [e for e in errors if "Failed to load resource" not in e],
              "; ".join(errors)[:200])
        b.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["live", "replay", "mock"])
    ap.add_argument("--url", default="http://127.0.0.1:8077")
    ap.add_argument("--record", default=str(ROOT / "data" / "ui_recorded_answers.json"))
    ap.add_argument("--shots", default=str(ROOT / "docs" / "screenshots"))
    a = ap.parse_args()
    if a.phase == "mock":
        run_mock(a.url, Path(a.record), Path(a.shots))
    else:
        run_live(a.url, Path(a.record), replay=a.phase == "replay")
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
