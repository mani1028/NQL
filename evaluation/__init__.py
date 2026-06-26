"""NQL evaluation ecosystem — prove correctness, don't just claim it.

Run the full report::

    python -m evaluation.report

Run a single corpus::

    python -m evaluation.report --corpus chinook

CI gate (fail if accuracy below threshold)::

    python -m evaluation.report --ci --min-accuracy 0.85
"""

__all__ = ["report", "accuracy", "latency", "memory"]
