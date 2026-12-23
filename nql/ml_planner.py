"""Backwards-compatible shim — canonical planner is ``RulePlanner`` in ``nql.rule_planner``."""

from .rule_planner import (
    AGG_DESC_WORDS,
    AGG_MEASURE_SYNONYMS,
    AGG_SUM_WORDS,
    PROJECTION_WORDS,
    RulePlanner,
    SORT_ASC_WORDS,
    SORT_COLUMN,
    SORT_DESC_WORDS,
    STOP_FILTER_VALUES,
)

MLPlanner = RulePlanner

__all__ = [
    "RulePlanner",
    "MLPlanner",
    "PROJECTION_WORDS",
    "STOP_FILTER_VALUES",
    "AGG_DESC_WORDS",
    "AGG_SUM_WORDS",
    "SORT_DESC_WORDS",
    "SORT_ASC_WORDS",
    "SORT_COLUMN",
    "AGG_MEASURE_SYNONYMS",
]
