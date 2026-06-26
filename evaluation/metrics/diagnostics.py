"""Subsystem-level diagnostic metrics for evaluation reports."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

# Map query categories/tags → diagnostic subsystem labels shown in reports.
SUBSYSTEM_FROM_CATEGORY = {
    "entity": "entity_selection",
    "projection": "projection_selection",
    "filter": "filter_extraction",
    "join": "join_planning",
    "aggregate": "aggregation_detection",
    "antijoin": "join_planning",
    "limit": "limit_detection",
    "sort": "sort_detection",
}

SUBSYSTEM_FROM_TAG = {
    "negative": "ambiguity_handling",
    "count": "aggregation_detection",
    "aggregate": "aggregation_detection",
    "avg": "aggregation_detection",
    "sort": "sort_detection",
    "limit": "limit_detection",
    "join": "join_planning",
    "antijoin": "join_planning",
}

SUBSYSTEM_LABELS = {
    "entity_selection": "Entity selection",
    "projection_selection": "Projection selection",
    "filter_extraction": "Filter extraction",
    "join_planning": "Join planning",
    "aggregation_detection": "Aggregation detection",
    "sort_detection": "Sort detection",
    "limit_detection": "Limit detection",
    "ambiguity_handling": "Ambiguity handling",
    "confidence_calibration": "Confidence calibration",
    "overall": "Overall accuracy",
}


@dataclass
class DiagnosticReport:
    subsystems: Dict[str, Dict[str, int]] = field(default_factory=dict)
    overall_total: int = 0
    overall_correct: int = 0

    @property
    def overall_accuracy(self) -> float:
        return self.overall_correct / self.overall_total if self.overall_total else 0.0

    def record(self, category: str, tags: List[str], passed: bool,
               expect_error: bool = False, clarification: bool = False,
               confidence_ok: Optional[bool] = None) -> None:
        keys = set()
        if category in SUBSYSTEM_FROM_CATEGORY:
            keys.add(SUBSYSTEM_FROM_CATEGORY[category])
        for tag in tags:
            if tag in SUBSYSTEM_FROM_TAG:
                keys.add(SUBSYSTEM_FROM_TAG[tag])
        if expect_error or tags == ["negative"]:
            keys.add("ambiguity_handling")
        if not keys:
            keys.add("overall")

        for key in keys:
            self.subsystems.setdefault(key, {"total": 0, "correct": 0})
            self.subsystems[key]["total"] += 1
            if passed:
                self.subsystems[key]["correct"] += 1

        if confidence_ok is not None:
            self.subsystems.setdefault("confidence_calibration", {"total": 0, "correct": 0})
            self.subsystems["confidence_calibration"]["total"] += 1
            if confidence_ok:
                self.subsystems["confidence_calibration"]["correct"] += 1

        self.overall_total += 1
        if passed:
            self.overall_correct += 1

    def merge(self, other: "DiagnosticReport") -> None:
        self.overall_total += other.overall_total
        self.overall_correct += other.overall_correct
        for key, bucket in other.subsystems.items():
            self.subsystems.setdefault(key, {"total": 0, "correct": 0})
            self.subsystems[key]["total"] += bucket["total"]
            self.subsystems[key]["correct"] += bucket["correct"]

    def format_table(self) -> str:
        lines = ["", "Diagnostics (by subsystem):", "",
                 f"{'Metric':<28} {'Score':>8}  {'(n)':>10}", "-" * 50]
        # Overall first
        if self.overall_total:
            pct = 100 * self.overall_accuracy
            lines.append(f"{'Overall accuracy':<28} {pct:>7.1f}%  ({self.overall_correct}/{self.overall_total})")
        for key in sorted(self.subsystems.keys()):
            if key == "overall":
                continue
            bucket = self.subsystems[key]
            if not bucket["total"]:
                continue
            label = SUBSYSTEM_LABELS.get(key, key.replace("_", " ").title())
            pct = 100 * bucket["correct"] / bucket["total"]
            lines.append(f"{label:<28} {pct:>7.1f}%  ({bucket['correct']}/{bucket['total']})")
        return "\n".join(lines)

    def to_dict(self) -> Dict:
        out = {
            "overall": {
                "total": self.overall_total,
                "correct": self.overall_correct,
                "accuracy": round(self.overall_accuracy, 4),
            },
            "subsystems": {},
        }
        for key, bucket in self.subsystems.items():
            acc = bucket["correct"] / bucket["total"] if bucket["total"] else 0.0
            out["subsystems"][key] = {
                "label": SUBSYSTEM_LABELS.get(key, key),
                "total": bucket["total"],
                "correct": bucket["correct"],
                "accuracy": round(acc, 4),
            }
        return out


def confidence_calibrated(passed: bool, confidence: float, expect_error: bool) -> bool:
    """High confidence should mean correct; low/error queries should have low confidence."""
    if expect_error:
        return confidence < 0.5
    if passed:
        return confidence >= 0.5
    return confidence < 0.7
