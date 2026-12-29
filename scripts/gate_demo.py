"""Show that a gate accepts a good candidate and rejects a regressed one.

Usage: python scripts/gate_demo.py SUITE GATE [OUTPUT_DIR]
"""

from __future__ import annotations

import sys
from pathlib import Path

from typer.main import get_command

from traceeval.cli import app


def traceeval(*args: str) -> int:
    """Run a CLI command in this process and return its exit code."""
    return get_command(app).main(list(args), prog_name="traceeval", standalone_mode=False) or 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    suite, gate = sys.argv[1:3]
    out = Path(sys.argv[3] if len(sys.argv) > 3 else f"out/{suite}")
    for name in ("baseline", "candidate-good", "candidate-regressed"):
        if traceeval("run", "-a", f"configs/agents/{suite}-{name}.yaml", "-o", str(out / f"{name}.json")):
            return 2
    codes = {}
    for name in ("candidate-good", "candidate-regressed"):
        baseline, candidate = str(out / "baseline.json"), str(out / f"{name}.json")
        traceeval("compare", baseline, candidate, "-o", str(out / f"compare-{name}.json"))
        config = f"configs/gates/{gate}.yaml"
        codes[name] = traceeval("gate", candidate, "-b", baseline, "-c", config, "-o", str(out / f"gate-{name}.json"))
    print(f"exit codes: {codes}")
    return 0 if codes == {"candidate-good": 0, "candidate-regressed": 1} else 1


if __name__ == "__main__":
    raise SystemExit(main())
