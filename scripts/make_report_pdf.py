"""Print the research report from the built documentation site.

Usage: mkdocs build --strict; python scripts/make_report_pdf.py [SITE_DIR]
"""

from __future__ import annotations

import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CSS = """
html,body{background:#fff!important;color-scheme:light!important}
.md-header,.md-sidebar,.md-footer,.md-top,.headerlink{display:none!important}
.md-content__inner{margin:0!important;padding:0!important} .md-typeset{font-size:10.5pt!important}
table,img,figure,p:has(img){break-inside:avoid} p:has(img){padding-top:6px} img{display:block} h2,h3{break-after:avoid}
"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    out = ROOT / "docs" / "assets" / "research-report.pdf"
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(color_scheme="light")
        page.goto(f"http://127.0.0.1:{server.server_port}/RESEARCH_REPORT/", wait_until="networkidle")
        page.evaluate("document.body.setAttribute('data-md-color-scheme', 'default')")
        page.add_style_tag(content=CSS)
        margin = {"top": "18mm", "bottom": "18mm", "left": "18mm", "right": "18mm"}
        page.pdf(path=out, format="A4", margin=margin, print_background=True)
        browser.close()
    server.shutdown()
    print("Wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
