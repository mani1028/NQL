# NQL Evaluation

**Prove it, don't claim it.** Every commit can show whether the planner improved or regressed.

## Quick start

```bash
python -m evaluation.report
python -m evaluation.report --corpus school --json out.json
python -m evaluation.report --ci --min-accuracy 0.85
```

## Structure

```
evaluation/
├── datasets/           # Schema + seed data + queries per corpus
│   ├── chinook/
│   ├── school/
│   ├── ecommerce/
│   ├── crm/
│   ├── hospital/
│   ├── northwind/      # Planned
│   ├── sakila/         # Planned
│   └── spider/         # Planned
├── runners/            # accuracy, latency, memory, registry
├── metrics/            # Subsystem diagnostics
├── reports/            # report.py, backend_compare.py
├── ci/                 # thresholds.json (v1.0 targets)
├── report.py           # ``python -m evaluation.report`` entry point
└── _utils.py
```

## Diagnostics

Reports include subsystem scores, not just overall accuracy:

```
Metric                          Score
Entity selection               100.0%
Projection selection           100.0%
Filter extraction              100.0%
Join planning                  100.0%
Aggregation detection           33.3%
...
```

## Capability benchmarks

Cross-schema capability suites (aggregation, sorting, negation, dates, joins):

```bash
python -m evaluation.reports.capabilities
python -m evaluation.reports.capabilities --capability aggregation --json cap.json
```

See `evaluation/capabilities/` and `docs/ROADMAP.md`.

## Backend comparison

```bash
python -m evaluation.reports.backend_compare
python -m evaluation.reports.backend_compare --json compare.json
```

Compares lexical / model2vec / fastembed / transformer / llm (when installed) on the same corpus.

## Adding a corpus

1. Create `evaluation/datasets/myschema/build.py` with `build(db_path: Path) -> str`
2. Add `evaluation/datasets/myschema/queries.json`
3. Register in `evaluation/runners/registry.py` (or auto-discover when added)
4. Run `python -m evaluation.report --corpus myschema`

## Query corpus format

Each `queries.json` entry:

```json
{
  "question": "show schools",
  "category": "entity",
  "tags": ["list", "single_table"],
  "expect_contains": ["from schools"],
  "optional": false,
  "expect_error": false
}
```

Categories map to planning breakdown: entity, projection, filter, join, aggregate, antijoin, limit, sort.

## CI

GitHub Actions runs:

```
pytest
python -m evaluation.report --execute --ci --min-accuracy 0.90
```

Raise `--min-accuracy` as the corpus grows toward 250+ queries per schema.

## Current results (2026-06-26, lexical backend)

| Corpus | Queries | Accuracy |
|---|---|---|
| chinook | 140 | 100% |
| northwind | 167 | 100% |
| sakila | 148 | 100% |
| pagila | 107 | 100% |
| school | 125 | 100% |
| crm | 86 | 100% |
| hospital | 85 | 100% |
| ecommerce | 70 | 100% |
| accounting | 123 | 100% |
| hrms | 124 | 100% |
| **Total** | **1,175** | **99.9%** |

Regenerate corpora: `python -m evaluation.scripts.generate_corpus`
