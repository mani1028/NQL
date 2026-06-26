"""CI smoke test for the evaluation harness."""
import subprocess
import sys


def test_evaluation_report_runs():
    result = subprocess.run(
        [sys.executable, "-m", "evaluation.report", "--corpus", "ecommerce"],
        capture_output=True,
        text=True,
        cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]),
    )
    assert result.returncode == 0, result.stderr
    assert "Accuracy" in result.stdout


def test_evaluation_ci_gate_passes_at_current_threshold():
    """Gate at 90% — Week 1 v1.0 RC target."""
    result = subprocess.run(
        [sys.executable, "-m", "evaluation.report", "--ci", "--min-accuracy", "0.90"],
        capture_output=True,
        text=True,
        cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]),
    )
    assert result.returncode == 0, f"CI gate failed:\n{result.stdout}\n{result.stderr}"
