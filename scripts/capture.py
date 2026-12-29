"""Capture dashboard screenshots from a running server.

Usage: python scripts/capture.py BASE_URL OUTPUT_DIR
Needs: pip install playwright, and Google Chrome.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

VIEW = {"width": 1440, "height": 900}


def targets(base: str) -> dict[str, str]:
    """Choose informative records from whatever the server holds."""
    api = httpx.Client(base_url=f"{base}/api", timeout=30)
    traces = api.get("/traces", params={"agent": "automation-agent", "limit": 200}).json()["items"]
    trace = max(traces, key=lambda t: (t["error_count"] > 0 and t["status"] == "ok", t["span_count"]))
    comparisons = api.get("/comparisons").json()
    worst = max(comparisons, key=lambda c: (c["overall"] == "regression", len(c["regressed_cases"])))
    support = next(c for c in comparisons if c["overall"] == "regression" and c["candidate"]["suite"] == "support")
    runs = api.get("/runs").json()["items"]
    run = next((r for r in runs if r["execution_kind"] == "llm" and r["has_judge"]), runs[0])
    return {
        "overview": "/",
        "traces": "/traces",
        "trace-waterfall": f"/traces/{trace['trace_id']}",
        "runs": "/runs",
        "run-detail": f"/runs/{run['run_id']}",
        "regressions": f"/regressions?id={worst['comparison_id']}",
        "regression-support": f"/regressions?id={support['comparison_id']}",
        "quality-gates": "/gates",
        "datasets": "/datasets",
        "human-evaluation": "/annotate",
        "judge-calibration": "/calibration",
        "resources": "/resources",
        "health": "/health",
    }


def shoot(job: tuple[str, str, Path, bool]) -> str:
    name, url, out, mobile = job
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        size = {"width": 390, "height": 844} if mobile else VIEW
        page = browser.new_page(viewport=size, device_scale_factor=1.5)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.add_init_script("localStorage.setItem('traceeval-reviewer', 'Preview')")
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("!document.body.innerText.includes('Loading…')")
        page.wait_for_timeout(300)
        if name.startswith("regression"):
            page.locator("text=exact McNemar").first.evaluate("e => scrollTo(0, e.closest('.panel').offsetTop - 24)")
            page.wait_for_timeout(200)
        page.screenshot(path=out / f"{name}.png")
        wide = page.evaluate("document.documentElement.scrollWidth > innerWidth")
        browser.close()
    return f"{name}: {'OVERFLOW ' if wide else ''}{errors or 'ok'}"


def main() -> None:
    base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    pages = targets(base)
    jobs = [(n, base + p, out, False) for n, p in pages.items()]
    jobs += [(f"mobile-{n}", base + pages[n], out, True) for n in ("overview", "trace-waterfall", "quality-gates")]
    with ThreadPoolExecutor(4) as pool:
        print("\n".join(pool.map(shoot, jobs)))


if __name__ == "__main__":
    main()
