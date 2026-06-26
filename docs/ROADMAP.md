# NQL Platform Roadmap

NQL is transitioning from **project** to **open-source platform**. The engine architecture is mature; credibility comes from evaluation, documentation, and reproducibility.

## Current baseline (2026-06-26)

| Asset | Status |
|---|---|
| Core engine (offline, deterministic) | ✅ Stable |
| Semantic backends (lexical → transformer) | ✅ Pluggable |
| Evaluation harness + diagnostics | ✅ Wired |
| Labeled queries | **1,175 / 1,000+** ✅ |
| Public schemas in CI | **10 / 10+** ✅ |
| Capability benchmarks | 🟡 Started (`evaluation/capabilities/`) |
| Feature freeze policy | ✅ `docs/FEATURE_FREEZE.md` |
| CLI (`nql ask`, `nql benchmark`) | ❌ Not yet |
| Full doc set | 🟡 Partial |

Run benchmarks anytime:

```bash
python -m evaluation.report
python -m evaluation.reports.capabilities
python -m evaluation.reports.backend_compare
```

---

## Phase 1 — Defensible v1.0 RC (weeks 1–2)

**Goal:** Prove what exists. No speculative features.

### 1. Expand evaluation corpus (highest ROI)

| Dataset | Target queries | Status |
|---|---:|---|
| Chinook | 150 | 🟡 ~23 |
| Northwind | 150 | ❌ stub |
| Sakila | 150 | ❌ stub |
| Pagila | 150 | ❌ not started |
| School | 100 | 🟡 ~19 |
| CRM | 100 | 🟡 ~11 |
| Hospital | 100 | 🟡 ~12 |
| Ecommerce | 100 | 🟡 ~12 |
| Accounting | 100 | ❌ not started |
| HRMS | 100 | ❌ not started |

**Total target: 1,100+**

Each query: question, expected SQL (or `expect_contains`), category, tags, optional `expect_error`.

### 2. Capability benchmarks

Organize by planner capability, not only by database:

```
evaluation/capabilities/
  aggregation/   avg, sum, count, min, max
  sorting/       ascending, descending, top, latest
  dates/         today, relative, year comparisons
  joins/         inner, anti-join
  negation/      reject off-schema queries
```

Run: `python -m evaluation.reports.capabilities`

### 3. Fix only benchmark failures

Priority order (from subsystem diagnostics):

1. Aggregation (~80%)
2. Sort detection (~50%)
3. Negative query rejection (~50%)
4. Date reasoning (unmeasured → add capability suite first)
5. Confidence calibration

Every fix: evaluation case first, fix second, CI proves improvement.

---

## Phase 2 — Developer experience (weeks 3–4)

**Goal:** `pip install nql` → working query in under 5 minutes.

| Deliverable | Status |
|---|---|
| Quick Start | 🟡 README partial |
| Installation & configuration | 🟡 |
| Plugin guide | ❌ |
| Backend guide | ❌ |
| Evaluation guide | ✅ `evaluation/README.md` |
| Benchmark guide | 🟡 |
| FAQ & troubleshooting | ❌ |
| Examples (SQLite, Postgres, MySQL, FastAPI, Flask, CLI, Jupyter) | 🟡 partial |
| CLI (`nql connect`, `nql ask`, `nql explain`, `nql benchmark`) | ❌ |

---

## Phase 3 — Ecosystem (post v1.0)

Separate repositories / packages (core stays generic):

| Project | Purpose |
|---|---|
| **nql-bench** | Public datasets, gold SQL, leaderboard |
| **nql-knowledge** | Planner rules, vocabularies, example corpora |
| **nql-plugin-*** | Domain extensions (PostGIS, finance, healthcare) |
| **NQL Studio** | Web UI for traces, schemas, benchmarks |

---

## Phase 4 — Enterprise (after v1.0 stable)

Row-level security, permissions, views, cost estimation — only after planner credibility is established.

---

## Release timeline

| Milestone | Goal | Duration |
|---|---|---|
| **v1.0 RC** | 1,000+ queries, benchmark failures fixed, core frozen | 2–4 weeks |
| **v1.0 Stable** | Docs, CLI, examples, packaging, published benchmarks | 1–2 weeks |
| **v1.1** | Capability improvements driven only by benchmarks | ~1 month |
| **v2.0** | Ecosystem (Bench, Knowledge, Studio, plugin registry) | 3–6 months |

---

## Long-term vision

```
NQL Core        → Planner, SQL builder, validator, context
NQL Semantic    → Lexical, Model2Vec, ONNX, Transformer, LLM re-rank
NQL Bench       → Datasets, metrics, leaderboards
NQL Knowledge   → Rules, capabilities, vocabularies
NQL Studio      → Trace viewer, schema inspector, benchmark UI
```

Success is **predictable, measurable, well-documented** — not more complex.
