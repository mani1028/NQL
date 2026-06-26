# NQL Core v1.0 — Feature Freeze

**Effective:** 2026-06-26  
**Scope:** `nql/` core planner, engine, validator, and public API

NQL has reached architectural maturity. From this point until **v1.0 Stable**, the core engine is **frozen**. Work shifts from adding features to improving **confidence, coverage, and adoption**.

## What enters the core

| Change type | Requirement |
|---|---|
| Bug fix | Reproducible evaluation case **before** the fix |
| Planner improvement | Failing capability or corpus query **before** the change |
| New capability | Positive + negative + edge cases in `evaluation/capabilities/` |
| Refactor | Zero accuracy regression; CI must pass |

## What does not enter before v1.0

- AI agents or conversational orchestration
- Autonomous planner repair
- Automatic retraining or self-modifying rules
- LLM-generated SQL
- Speculative features without benchmark coverage

## Release discipline

Every release must publish:

1. Overall accuracy (`python -m evaluation.report`)
2. Subsystem diagnostics (entity, projection, filters, joins, aggregation, sort, ambiguity)
3. Capability scores (`python -m evaluation.reports.capabilities`)
4. Backend comparison when semantic extras change (`python -m evaluation.reports.backend_compare`)

## v1.0 targets

See `evaluation/ci/thresholds.json` and `docs/ROADMAP.md`.

## Exceptions

Only the maintainers may approve an exception. Exceptions require:

- Written rationale in the PR
- Benchmark impact analysis
- Updated evaluation cases

The goal is predictable, measurable, evidence-backed evolution — not feature accumulation.
