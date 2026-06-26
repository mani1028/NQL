class ConfidenceEngine:
    @staticmethod
    def calculate(
        matcher_score: float,
        planner_score: float,
        join_score: float,
        coverage: float = 1.0,
    ) -> float:
        """Unified confidence score (0-1) that reflects actual understanding.

        - ``matcher_score``: best semantic match score (0-150 scale, normalized).
        - ``planner_score``: planner self-assessed confidence (0-1).
        - ``join_score``:    confidence in chosen join paths (0-1).
        - ``coverage``:      fraction of meaningful query tokens resolved (0-1).

        Coverage acts as a multiplier so that a query with many unresolved tokens
        can never report high confidence (prevents inflated scores).
        """
        norm_matcher = min(matcher_score / 100.0, 1.0)

        base = (0.45 * norm_matcher) + (0.30 * planner_score) + (0.15 * join_score) + (0.10 * coverage)
        # Coverage gate: blend toward coverage so unresolved tokens drag it down.
        confidence = base * (0.6 + 0.4 * coverage)
        return round(min(max(confidence, 0.0), 1.0), 4)
