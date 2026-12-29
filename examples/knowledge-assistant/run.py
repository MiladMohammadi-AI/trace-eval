"""Run this example from any directory: python examples/knowledge-assistant/run.py"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results" / "examples" / "knowledge-assistant"
command = [sys.executable, "scripts/gate_demo.py", "knowledge", "pull-request", str(OUTPUT)]
raise SystemExit(subprocess.run(command, cwd=ROOT, env=os.environ, check=False).returncode)
