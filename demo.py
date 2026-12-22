"""Demo: gate passes the good set (exit 0) and fails the bad set (exit 1).
Synthetic trajectories only. Run: python3 demo.py
"""
import json
import subprocess
import sys
from pathlib import Path

from trajectory_gate import run_gate

HERE = Path(__file__).parent
spec = json.loads((HERE / "data/spec.json").read_text())


def show(name: str, fname: str) -> int:
    trajs = json.loads((HERE / "data" / fname).read_text())
    report = run_gate(trajs, spec, threshold=0.8)
    print(f"=== {name} ===")
    print(report.render())
    # Also prove the CLI exit code CI would see.
    proc = subprocess.run(
        [sys.executable, "-m", "trajectory_gate.gate",
         "--trajectories", f"data/{fname}", "--spec", "data/spec.json",
         "--threshold", "0.8"],
        cwd=HERE, capture_output=True, text=True)
    print(f"CLI exit code: {proc.returncode}\n")
    return proc.returncode


def main() -> None:
    good = show("GOOD trajectories", "good_trajectories.json")
    bad = show("BAD trajectories", "bad_trajectories.json")
    print(f"summary: good set exit={good} (want 0), bad set exit={bad} (want 1)")


if __name__ == "__main__":
    main()
