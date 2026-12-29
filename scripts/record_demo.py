"""Record a short walk through a running dashboard as MP4 and GIF.

Usage: python scripts/record_demo.py BASE_URL      (needs playwright, Chrome and ffmpeg)
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from capture import targets
from playwright.sync_api import Page, sync_playwright

OUT = Path(__file__).resolve().parents[1] / "assets" / "marketing"
SIZE = {"width": 1280, "height": 720}


def caption(page: Page, text: str) -> None:
    page.evaluate(
        """text => {
          const e = document.getElementById('cap') || document.body.appendChild(Object.assign(document.createElement('div'), {id: 'cap'}));
          e.style = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#e6edf7;color:#0a0f1a;padding:12px 22px;' +
            'border-radius:10px;font:600 20px Segoe UI,sans-serif;z-index:99;white-space:nowrap';
          e.textContent = text; }""",
        text,
    )


def scroll(page: Page, distance: int) -> None:
    for _ in range(20):
        page.mouse.wheel(0, distance / 20)
        page.wait_for_timeout(25)


def main() -> None:
    base = sys.argv[1].rstrip("/")
    pages = targets(base)
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        context = browser.new_context(viewport=SIZE, record_video_dir=folder, record_video_size=SIZE)
        page = context.new_page()

        def visit(name: str, text: str, pause: int = 2600) -> None:
            page.goto(base + pages[name], wait_until="networkidle")
            caption(page, text)
            page.wait_for_timeout(pause)

        visit("overview", "Every agent run is traced and evaluated")
        visit("trace-waterfall", "See every model call, tool call and retry", 1400)
        page.get_by_text("execute_tool create_purchase_order").first.click()
        caption(page, "This tool failed, and the agent tried again")
        page.wait_for_timeout(2600)
        visit("regressions", "A friendlier prompt without its citation rules, on a real local model", 1600)
        page.locator("text=exact McNemar").first.evaluate(
            "e => scrollTo({top: e.closest('.panel').offsetTop - 24, behavior: 'smooth'})"
        )
        page.wait_for_timeout(700)
        caption(page, "No errors, but every case failed a check")
        page.wait_for_timeout(2600)
        visit("quality-gates", "The gate returns exit code 1", 1200)
        scroll(page, 480)
        page.wait_for_timeout(2400)
        video = page.video.path()
        context.close()
        browser.close()
        OUT.mkdir(parents=True, exist_ok=True)
        ffmpeg = ["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", str(video)]
        subprocess.run(
            [
                *ffmpeg,
                "-c:v",
                "libx264",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(OUT / "demo.mp4"),
            ],
            check=True,
        )
        palette = (
            "fps=8,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=none"
        )
        subprocess.run([*ffmpeg, "-vf", palette, str(OUT / "demo.gif")], check=True)
    for name in ("demo.mp4", "demo.gif"):
        print(name, f"{(OUT / name).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
