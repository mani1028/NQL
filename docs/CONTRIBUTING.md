# Contributing to NQL

NQL is a **deterministic, evidence-backed** query planner. Contributions should make the project more trustworthy, not more opaque.

Read `docs/FEATURE_FREEZE.md` before opening a planner PR.

## Benchmark-first workflow

1. **Reproduce** — add or identify a failing case in `evaluation/datasets/` or `evaluation/capabilities/`
2. **Run** — `python -m evaluation.report` and/or `python -m evaluation.reports.capabilities`
3. **Fix** — minimal planner change targeting the failure
4. **Prove** — same commands show improvement; `pytest` passes
5. **Document** — note the capability or subsystem affected in the PR

No evaluation case → no core planner change (exceptions require maintainer approval).

## Query corpus format

```json
{
  "question": "average invoice total",
  "category": "aggregate",
  "tags": ["aggregate", "avg"],
  "expect_contains": ["avg(", "invoices"],
  "optional": false,
  "expect_error": false
}
```

Capability queries add a schema binding:

```json
{
  "schema": "chinook",
  "question": "average invoice total",
  "kind": "positive",
  "expect_contains": ["avg(", "invoices"]
}
```

## Running tests

```bash
pytest
python -m evaluation.report --ci --min-accuracy 0.75
python -m evaluation.reports.capabilities
```

## What we welcome

- Labeled queries for public schemas (Chinook, Northwind, Sakila, …)
- Capability test cases (positive, negative, ambiguous, edge)
- Documentation and examples
- Plugin packages (domain vocabulary, custom validators)
- Benchmark infrastructure improvements

## What we defer before v1.0

- LLM-generated SQL
- Autonomous repair / self-modifying rules
- Features without evaluation coverage

## Code style

Match surrounding code. Minimal diffs. No drive-by refactors.
