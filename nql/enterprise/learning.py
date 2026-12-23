import json
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List


class FeedbackManager:
    """Persists user query feedback and corrections as JSONL."""

    def __init__(self, feedback_file: str = "data/feedback_inbox.jsonl"):
        self.feedback_file = feedback_file
        dirname = os.path.dirname(self.feedback_file)
        if dirname:
            os.makedirs(dirname, exist_ok=True)

    def record_feedback(
        self,
        question: str,
        predicted_plan: Dict[str, Any],
        user_correction: Optional[Dict[str, Any]] = None,
        rating: int = 1,
    ) -> Dict[str, Any]:
        """Save a user feedback record to the JSONL log."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": question,
            "prediction": predicted_plan,
            "correction": user_correction,
            "rating": rating,
        }
        with open(self.feedback_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return entry

    def load_feedback(self) -> List[Dict[str, Any]]:
        """Read all recorded feedback entries."""
        if not os.path.exists(self.feedback_file):
            return []
        entries: List[Dict[str, Any]] = []
        with open(self.feedback_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))
        return entries

    def export_retraining_set(self) -> str:
        """Return the feedback JSONL path for offline analysis or regression tests."""
        return self.feedback_file
