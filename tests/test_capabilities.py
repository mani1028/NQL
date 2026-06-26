"""Capability benchmark smoke test."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_capability_report_runs():
    result = subprocess.run(
        [sys.executable, "-m", "evaluation.reports.capabilities", "--capability", "aggregation"],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "Capability Benchmark" in result.stdout
