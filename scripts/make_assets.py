"""Render the logo, banners, diagrams and LinkedIn carousel with Chrome.

Usage: python scripts/make_assets.py      (needs playwright and Google Chrome)
Run scripts/make_results.py and scripts/capture.py first. Numbers come from results/.
"""

from __future__ import annotations

import base64
import json
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MARKETING = ROOT / "assets" / "marketing"
DRAFTS = ROOT / "drafts"  # Not in Git. LinkedIn material is published only after approval.
CYAN, VIOLET, GREEN, RED, AMBER = "#22d3ee", "#a78bfa", "#34d399", "#f87171", "#fbbf24"
MARK = """<svg viewBox="0 0 64 64" class="mark"><g fill="none" stroke-linecap="round" stroke-width="7">
<path d="M11 17h42" stroke="{c}"/><path d="M19 31h15" stroke="{v}"/><path d="m26 45 8 8 19-22" stroke="{g}" stroke-linejoin="round"/></g></svg>"""
DARK_MARK = MARK.format(c=CYAN, v="#8b5cf6", g=GREEN)
LIGHT_MARK = MARK.format(c="#0891b2", v="#7c3aed", g="#059669")
STYLE = """
*{box-sizing:border-box;margin:0}
body{font-family:'Segoe UI',system-ui,sans-serif;color:#e6edf7;background:#0a0f1a;width:100vw;height:100vh;overflow:hidden;-webkit-print-color-adjust:exact}
.mark{width:1em;height:1em;flex:none;overflow:visible}
.brand{display:flex;align-items:center;gap:.28em;font-weight:700;letter-spacing:-.025em;line-height:1}
.muted{color:#9aa8bd}
img{display:block}
text{font-family:'Segoe UI',system-ui,sans-serif}
"""


def image(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def box(x: int, y: int, title: str, sub: str, color: str = "#3a4a68", w: int = 250, h: int = 110) -> str:
    lines = sub.split("\n")
    top = y + h / 2 - 11 * len(lines)
    text = f'<text x="{x + w / 2}" y="{top + 6}" text-anchor="middle" font-size="23" font-weight="600" fill="#e6edf7">{escape(title)}</text>'
    for i, line in enumerate(lines):
        text += f'<text x="{x + w / 2}" y="{top + 34 + i * 23}" text-anchor="middle" font-size="17" fill="#9aa8bd">{escape(line)}</text>'
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#111827" stroke="{color}" stroke-width="2"/>{text}'


def arrow(points: str, label: str = "", at: tuple[int, int] | None = None, color: str = "#7f8fa9") -> str:
    text = (
        f'<text x="{at[0]}" y="{at[1]}" text-anchor="middle" font-size="16" fill="#9aa8bd">{escape(label)}</text>'
        if at
        else ""
    )
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" marker-end="url(#a)"/>{text}'


def diagram(title: str, height: int, *parts: str) -> tuple[str, int, int]:
    svg = (
        f'<svg viewBox="0 0 1600 {height}" width="1600" height="{height}"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5"'
        ' markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" fill="#7f8fa9"/></marker></defs>'
        f'<text x="50" y="72" font-size="34" font-weight="700" fill="#e6edf7">{escape(title)}</text>{"".join(parts)}</svg>'
    )
    return svg, 1600, height


def architecture() -> tuple[str, int, int]:
    return diagram(
        "TraceEval architecture", 780,
        box(50, 130, "AI agent", "your application"), box(360, 130, "Instrumentation", "OpenTelemetry SDK\nredacts secrets", CYAN),
        box(700, 130, "Trace ingestion", "validates and\nredacts again", CYAN),
        box(1010, 130, "SQLite", "traces, runs,\nlabels, decisions", "#3a4a68", 230, 340), box(1310, 130, "Dashboard and API", "local by default", "#3a4a68", 240),
        box(50, 360, "Golden dataset", "versioned cases"), box(360, 360, "Runner", "one agent version", VIOLET),
        box(700, 360, "Evaluators", "rules first,\nthen LLM judge", VIOLET), box(1310, 360, "Human labels", "blind to the judge", "#3a4a68", 240),
        box(700, 600, "Paired comparison", "case by case,\nwith intervals", GREEN), box(1010, 600, "Quality gate", "versioned limits", GREEN, 230),
        box(1310, 600, "CI pipeline", "exit code 0 or not", GREEN, 240),
        arrow("300,185 358,185"), arrow("610,185 698,185", "OTLP", (654, 174)), arrow("950,185 1008,185"), arrow("1240,185 1308,185"),
        arrow("300,415 358,415"), arrow("610,415 698,415"), arrow("950,415 1008,415"), arrow("1310,415 1242,415"),
        arrow("485,360 485,300 175,300 175,242", "runs every case", (330, 290)),
        arrow("1125,470 1125,535 825,535 825,598"), arrow("950,655 1008,655"), arrow("1240,655 1308,655"),
    )  # fmt: skip


def tracing() -> tuple[str, int, int]:
    spans = [
        (0, 560, 0, "invoke_agent support-agent", "gen_ai.agent.version, traceeval.run.id", "#64748b"),
        (1, 170, 10, "chat qwen3", "gen_ai.usage.input_tokens, finish reason", "#8b5cf6"),
        (1, 120, 190, "execute_tool get_order", "gen_ai.tool.name, retries, status", CYAN),
        (1, 90, 320, "retrieval handbook", "document IDs and scores", "#0891b2"),
        (1, 130, 420, "chat qwen3", "gen_ai.usage.output_tokens", "#8b5cf6"),
    ]
    parts = [
        '<text x="50" y="112" font-size="18" fill="#9aa8bd">One request becomes one trace. Bar lengths are illustrative.</text>'
    ]
    for i, (depth, width, start, name, attributes, color) in enumerate(spans):
        y = 160 + i * 84
        parts.append(
            f'<text x="{50 + depth * 32}" y="{y + 16}" font-size="21" font-weight="600" fill="#e6edf7">{name}</text>'
            f'<text x="{50 + depth * 32}" y="{y + 42}" font-size="16" fill="#9aa8bd">{attributes}</text>'
            f'<rect x="{520 + start}" y="{y + 4}" width="{width}" height="26" rx="4" fill="{color}"/>'
        )
    parts += [
        f'<circle cx="{520 + 552}" cy="177" r="7" fill="{GREEN}" stroke="#0a0f1a" stroke-width="2"/>',
        '<text x="50" y="610" font-size="17" fill="#9aa8bd">The green dot is a gen_ai.evaluation.result event. Prompts, answers and tool arguments are left out unless you allow them.</text>',
        box(1250, 150, "OTLP exporter", "HTTP, protobuf or JSON", CYAN, 300), box(1250, 310, "TraceEval", "or any OpenTelemetry\nbackend", CYAN, 300),
        box(1250, 470, "Trace view", "waterfall and details", "#3a4a68", 300, 90),
        arrow("1105,177 1248,177"), arrow("1400,260 1400,308"), arrow("1400,420 1400,468"),
    ]  # fmt: skip
    return diagram("OpenTelemetry tracing for one agent request", 660, *parts)


def pipeline() -> tuple[str, int, int]:
    return diagram(
        "Evaluation pipeline", 600,
        box(50, 150, "Golden case", "input and expected\nbehaviour"), box(370, 150, "Agent run", "fresh synthetic world", VIOLET),
        box(690, 150, "Deterministic checks", "13 evaluators", VIOLET, 260), box(1020, 150, "LLM judge", "optional, versioned", VIOLET, 230),
        box(1320, 150, "Run record", "metrics and versions", "#3a4a68", 230),
        box(1020, 400, "Human labels", "calibrate the judge", "#3a4a68", 230),
        box(1320, 400, "Comparison", "baseline and\ncandidate, paired", GREEN, 230),
        box(50, 400, "Six outcomes", "improvement, acceptable variation, warning,\nregression, insufficient evidence, invalid comparison", GREEN, 570),
        arrow("300,205 368,205"), arrow("620,205 688,205"), arrow("950,205 1018,205"), arrow("1250,205 1318,205"),
        arrow("1135,400 1135,262"), arrow("1435,260 1435,398"), arrow("1435,510 1435,555 335,555 335,512"),
    )  # fmt: skip


def gate() -> tuple[str, int, int]:
    return diagram(
        "CI quality gate", 640,
        box(50, 250, "Pull request", "changes a prompt,\nmodel or tool"), box(380, 140, "Baseline run", "from the target branch", VIOLET),
        box(380, 360, "Candidate run", "from the pull request", VIOLET), box(710, 250, "Compare", "same cases, paired", CYAN), box(1010, 250, "Gate", "limits from the\ntarget branch", CYAN, 200),
        box(1300, 110, "Exit 0", "limits met", GREEN, 250, 100), box(1300, 255, "Exit 1", "a limit was broken", RED, 250, 100),
        box(1300, 400, "Exit 3 or 4", "missing evidence or\ninvalid comparison", AMBER, 250),
        arrow("300,290 340,290 340,195 378,195"), arrow("300,320 340,320 340,415 378,415"),
        arrow("630,195 670,195 670,290 708,290"), arrow("630,415 670,415 670,320 708,320"), arrow("960,305 1008,305"),
        arrow("1210,290 1255,290 1255,160 1298,160"), arrow("1210,305 1298,305"), arrow("1210,320 1255,320 1255,455 1298,455"),
        '<text x="50" y="590" font-size="18" fill="#9aa8bd">A failed gate blocks merging only when the repository makes this check required in its branch protection rules.</text>',
    )  # fmt: skip


def percent(run: dict, metric: str) -> str:
    return f"{run['metrics'][metric]['value'] * 100:.0f}%"


def read(path: str) -> dict:
    return json.loads((ROOT / "results" / path).read_text(encoding="utf-8"))


def slides() -> str:
    good, bad = read("llm/knowledge-baseline-heldout.json"), read("llm/knowledge-candidate-heldout.json")
    support = read("examples/customer-support/candidate-regressed.json")
    comparison = read("examples/customer-support/compare-candidate-regressed.json")
    speed = read("benchmarks.json")
    model = good["agent"]["config"]["model"]["id"]
    cases = len(good["cases"])
    lost = comparison["success_test"]["lost"]
    violations = [c for c in bad["cases"] if any(e["passed"] is False for e in c["evaluations"])]
    broken, wrong = len(violations), sum(c["judge"]["passed"] is True for c in violations)

    def stat(value: str, label: str, color: str = "#e6edf7") -> str:
        return f'<div class="stat"><b style="color:{color}">{value}</b><span>{label}</span></div>'

    pages = [
        f"""<h1>What Happens When Your AI Agent Gets Worse After an Update?</h1>
        <p>TraceEval is an open-source tool that traces AI agents, tests every version and fails the build when quality drops.</p>
        <img class="shot" src="{image(ROOT / "screenshots/regressions.png")}">""",
        f"""<h2>Nothing crashed. The answers got worse.</h2>
        <p>I rewrote a prompt in a friendlier tone and dropped its citation rules. The local model ({model}) answered {cases} held-out questions without a single error.</p>
        <div class="stats">{stat(percent(good, "citation_accuracy"), "cited the right source before", GREEN)}{stat(percent(bad, "citation_accuracy"), "cited it after", RED)}
        {stat(percent(bad, "fact_accuracy"), "of the new answers still had the right facts")}{stat(percent(bad, "error_rate"), "error rate after the change")}</div>
        <p>The prompt was made worse on purpose. Uptime and error dashboards would show nothing.</p>""",
        f"""<h2>Trace first, then evaluate</h2><img class="wide" src="{image(MARKETING / "architecture.png")}">
        <ul><li>OpenTelemetry spans for every agent, model, tool and retrieval step</li><li>Prompts and answers stay out of traces by default</li>
        <li>Versioned test cases and agent versions</li><li>Everything runs on one machine</li></ul>""",
        f"""<h2>Rules, then a judge, then a decision</h2><ol>
        <li><b>Deterministic checks</b> cover facts, citations, tool choice, arguments and JSON.</li>
        <li><b>An LLM judge</b> scores the rest. Ours accepted {wrong} of {broken} held-out answers that broke a rule.</li>
        <li><b>Paired comparison</b> tells a real drop from weak evidence.</li>
        <li><b>The CI gate</b> returns an exit code. Missing evidence never passes.</li></ol>"""
        f'<img class="wide" src="{image(MARKETING / "ci-gate.png")}">',
        f"""<h2>Measured, not estimated</h2><div class="stats">
        {stat(f"{lost} of {len(support['cases'])}", "cases lost by a rule-based test agent after its tool descriptions got worse. Gate: exit code 1.", RED)}
        {stat(f"{read('llm/knowledge-baseline-dev.json')['metrics']['model_compute_p50_ms']['value'] / 1000:.1f} s", f"median model time per answer, {model} on a laptop GPU")}
        {stat(f"{speed['span_overhead']['microseconds_per_recorded_span'] / 1000:.1f} ms", "to record one span")}
        {stat(f"{speed['ingestion']['spans_per_second'] / 1000:.1f}k", "spans stored per second")}</div>
        <img class="wide" style="width:80%;align-self:center" src="{image(ROOT / "docs/assets/charts/quality-comparison.png")}">""",
        """<h2>Useful, with limits</h2><ul><li>Test prompt, model and tool changes before you merge them</li><li>Find the step where an agent went wrong</li>
        <li>Check whether you can trust an LLM judge</li></ul>
        <h3>What it does not prove yet</h3><ul><li>The dataset is small and synthetic</li><li>The judge has not been checked against independent human labels</li><li>A gate blocks merging only if the check is required</li></ul>
        <p class="ask">How do you find out that an agent got worse?</p><p class="link">github.com/MiladMohammadi-AI/trace-eval</p>""",
    ]
    css = """@page{size:1080px 1350px;margin:0} body{width:1080px;height:auto;overflow:visible}
    section{width:1080px;height:1350px;padding:80px;display:flex;flex-direction:column;gap:44px;break-after:page;overflow:hidden;background:#0a0f1a}
    section:last-child{break-after:auto} h1{font-size:82px;line-height:1.08;letter-spacing:-.03em} h2{font-size:66px;line-height:1.1;letter-spacing:-.025em}
    h3{font-size:42px} p,li{font-size:36px;line-height:1.42;color:#c3cede} ul,ol{padding-left:44px;display:grid;gap:20px} li b{color:#e6edf7}
    footer{margin-top:auto;display:flex;justify-content:space-between;font-size:30px;color:#9aa8bd} footer .brand{color:#e6edf7;font-size:34px}
    .wide,.shot{width:100%;border-radius:14px;border:1px solid #243047} .stats{display:grid;grid-template-columns:1fr 1fr;gap:28px}
    .stat{background:#111827;border:1px solid #243047;border-radius:16px;padding:36px} .stat b{display:block;font-size:88px;line-height:1.1;letter-spacing:-.03em}
    .stat span{display:block;margin-top:14px;font-size:31px;line-height:1.35;color:#c3cede} .ask{font-size:46px;font-weight:600;color:#e6edf7} .link{color:#22d3ee}"""
    body = "".join(
        f'<section>{page}<footer><span class="brand">{DARK_MARK}TraceEval</span><span>{i} / {len(pages)}</span></footer></section>'
        for i, page in enumerate(pages, 1)
    )
    return f"<style>{STYLE}{css}</style>{body}"


def banner(width: int, height: int, size: int, picture: bool) -> str:
    shot = f'<img src="{image(ROOT / "screenshots/trace-waterfall.png")}">' if picture else ""
    return f"""<style>{STYLE} main{{display:flex;height:100%;align-items:center;padding:0 {width // 18}px;gap:{width // 20}px}}
    .text{{flex:none;width:{44 if picture else 90}%}} .brand{{font-size:{size}px}} p{{margin-top:{size // 3}px;font-size:{size * 0.4}px;line-height:1.35}}
    img{{width:{width * 0.62}px;border:1px solid #243047;border-radius:12px;align-self:flex-start;margin-top:{height // 8}px}}</style>
    <main><div class="text"><div class="brand">{DARK_MARK}TraceEval</div><p class="muted">Observability and Continuous Evaluation for AI Agents</p></div>{shot}</main>"""


def main() -> None:
    MARKETING.mkdir(parents=True, exist_ok=True)
    DRAFTS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")

        def shoot(name: str, html: str, width: int, height: int, scale: float = 1, clear: bool = False) -> None:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale)
            page.set_content(html, wait_until="load")
            folder = DRAFTS if name.startswith("linkedin") else MARKETING
            page.screenshot(path=folder / f"{name}.png", omit_background=clear)
            page.close()

        for name, mark, ink in (("logo-dark", DARK_MARK, "#e6edf7"), ("logo-light", LIGHT_MARK, "#0f172a")):
            style = f"<style>{STYLE} body{{background:transparent;color:{ink};font-size:96px;display:grid;place-items:center}}</style>"
            shoot(name, f'{style}<div class="brand">{mark}TraceEval</div>', 620, 140, 2, clear=True)
        for name, (svg, width, height) in {
            "architecture": architecture(), "otel-tracing": tracing(), "evaluation-pipeline": pipeline(), "ci-gate": gate(),
        }.items():  # fmt: skip
            shoot(name, f"<style>{STYLE}</style>{svg}", width, height, 1.5)
        shoot("github-banner", banner(1280, 320, 84, True), 1280, 320, 2)
        shoot("social-preview", banner(1280, 640, 92, True), 1280, 640)
        shoot("linkedin-cover", banner(1584, 396, 96, True), 1584, 396)
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.set_content(slides(), wait_until="load")
        for i in range(1, 7):
            tall = page.evaluate(
                f"(e => e.scrollHeight > e.clientHeight)(document.querySelectorAll('section')[{i - 1}])"
            )
            assert not tall, f"slide {i} overflows"
        page.pdf(path=DRAFTS / "linkedin-carousel.pdf", width="1080px", height="1350px", print_background=True)
        browser.close()
    print("Wrote", ", ".join(sorted(f.name for f in MARKETING.iterdir())))


if __name__ == "__main__":
    main()
