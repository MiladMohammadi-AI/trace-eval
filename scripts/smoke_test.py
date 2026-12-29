"""Click through the dashboard in Chrome, on a temporary database.

Usage: python scripts/smoke_test.py     (needs playwright, Google Chrome and a built frontend)
Labels saved here are test input and are deleted with the database.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-c", "from traceeval.cli import app; app()"]


def label_answer(page: Page) -> None:
    page.locator("input:not([type=radio])").first.fill("smoke-test")
    page.get_by_role("button").filter(has_text="tart").first.click()
    page.wait_for_selector("text=Your judgement")
    page.get_by_label("Yes").nth(0).check()
    page.get_by_label("Yes").nth(1).check()
    page.get_by_label("5. Meets it fully").check()
    page.get_by_label("Accept", exact=True).check()
    page.locator("textarea").fill("Smoke test input.")
    page.get_by_role("button", name="Save and continue").click()
    page.wait_for_selector("text=1 labelled")
    assert page.get_by_text("LLM judge").count() == 0, "the judge must stay hidden until the review is finished"


def start_run(page: Page) -> None:
    options = page.locator("select").first.locator("option").all_text_contents()
    page.locator("select").first.select_option(label=next(o for o in options if "support-agent 1.0.0" in o))
    page.get_by_role("button", name="Start evaluation").click()
    page.locator("tbody").get_by_text("support-agent 1.0.0").nth(1).wait_for(timeout=30_000)


def apply_gate(page: Page) -> None:
    for index, version in ((1, "1.0.0"), (2, "1.2.0")):
        options = page.locator("select").nth(index).locator("option").all_text_contents()
        page.locator("select").nth(index).select_option(
            label=next(o for o in options if f"support-agent {version}" in o)
        )
    page.get_by_role("button", name="Apply gate").click()
    page.wait_for_selector("text=Gate failed")


def expect(text: str) -> Callable[[Page], None]:
    return lambda page: page.wait_for_selector(f"text={text}") and None


STEPS: list[tuple[str, str, Callable[[Page], None]]] = [
    ("overview", "/", expect("Needs attention")),
    ("traces", "/traces", expect("Every recorded agent execution")),
    ("run page", "/runs", start_run),
    ("traces of the new run", "/traces?search=su-002", expect("evaluation_case su-002")),
    ("compare", "/compare", expect("Baseline")),
    ("regressions", "/regressions", expect("Regression")),
    ("gate", "/gates", apply_gate),
    ("datasets", "/datasets", expect("Valid")),
    ("labelling", "/annotate", label_answer),
    ("calibration", "/calibration", expect("20 needed")),
    ("resources", "/resources", expect("Tool execution")),
    ("health", "/health", expect("Telemetry ingestion")),
]


def main() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base, failures = f"http://127.0.0.1:{port}", 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = {**os.environ, "TRACEEVAL_DB": f"{folder}/smoke.db", "PYTHONIOENCODING": "utf-8"}
        files = [
            *ROOT.glob("results/examples/customer-support/*.json"),
            *ROOT.glob("results/llm/knowledge-*-calibration.json"),
        ]
        subprocess.run([*CLI, "import", *map(str, files)], cwd=ROOT, env=env, check=True, capture_output=True)
        server = subprocess.Popen(
            [*CLI, "serve", "--port", str(port)],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(80):
                try:
                    httpx.get(f"{base}/api/health", timeout=2)
                    break
                except httpx.HTTPError:
                    time.sleep(0.25)
            with sync_playwright() as p:
                page = p.chromium.launch(channel="chrome").new_page(viewport={"width": 1440, "height": 900})
                page.set_default_timeout(10_000)
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                for name, path, action in STEPS:
                    try:
                        page.goto(base + path, wait_until="networkidle")
                        action(page)
                        assert not errors, errors
                        print("PASS", name)
                    except Exception as error:
                        failures += 1
                        print("FAIL", name, str(error).splitlines()[0])
                        errors.clear()
        finally:
            server.terminate()
            server.wait(10)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
