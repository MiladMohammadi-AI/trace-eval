"""Run this example from any directory: python examples/customer-support/run.py"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results" / "examples" / "customer-support"
command = [sys.executable, "scripts/gate_demo.py", "support", "structured-output", str(OUTPUT)]
raise SystemExit(subprocess.run(command, cwd=ROOT, env=os.environ, check=False).returncode)
