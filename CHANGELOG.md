# Changelog - NQL

## [3.0.0] - 2026-06-26

### Major Milestone: Offline-First, Lightweight, Plug-and-Play

#### Architecture
- **Pluggable semantic backends (`nql/semantic/`):** `lexical` (default, offline,
  ~0 RAM), `model2vec` (static embeddings, no torch), `fastembed` (ONNX),
  `transformer` (sentence-transformers), and `llm` (re-rank only). `auto`
  selects the best installed backend and always falls back to lexical.
- **Model is now an extension, not a dependency.** Core install requires only
  SQLAlchemy, RapidFuzz and Pydantic. torch/transformers/sklearn are optional
  extras and are never imported at runtime unless explicitly selected.
- **Truly offline:** the engine no longer downloads a model on startup. It runs
  with zero network access out of the box.
- **New public API `NQL`** with auto-backend selection, convenience formatters
  (`table`/`json`/`csv`/`markdown`) and stateful chat commands. `ERPBot` remains
  as a backward-compatible alias.

#### Accuracy & correctness
- **Multi-turn memory is now actually wired** into `ask()` (was previously
  never updated). Conservative context inheritance prevents cross-entity leakage.
- **No hardcoded synonyms:** gender/status/etc. filters are now derived from
  profiled data values instead of baked-in dictionaries. Domain vocabulary is
  opt-in via plugins (which are now wired into the matcher).
- **Honest confidence:** added a token-coverage factor so unresolved tokens
  lower confidence; a coverage gate prevents bogus queries from fuzzy matches.
- **Targeted clarification:** ambiguity is only raised for a single concept that
  ties across multiple tables when no primary table is named (fixes the previous
  trigger-happy clarifier).
- **Primary-entity tie-breaking** by query position and row count.
- **Numeric comparison filters** ("over 100", "before 2020", "at least 5").
- Fixed word-overlap filter bug (`name = 'named'`) via word-boundary matching.

#### Schema & profiling
- Scanner now captures indexes, unique constraints and nullability; richer
  alias generation (CamelCase/snake/plural-singular).
- Profiler now collects row counts, sample values and numeric/date ranges.

#### Output & formats
- Added CSV and Markdown output modes and `/csv`, `/markdown`, `/schema`,
  `/history`, `/reset`, `/help` commands.

#### Packaging & tooling
- `pyproject.toml` rewritten with optional extras (`semantic`, `onnx`, `torch`,
  `llm`, `postgres`, `mysql`, `server`, `dev`).
- Offline test suite (35 tests) and a dependency-light benchmark harness
  (latency + tracemalloc RAM, no torch/psutil).
- Removed throwaway development scripts from the repo root.

## [2.0.0] - 2026-06-10

### Major Milestone: Master Upgrade

#### 🚀 New Features
- **Multi-Schema Support:** Full isolation for multi-tenant ERPs (e.g. Postgres schemas).
- **Projection Engine:** Intelligent column selection (e.g. "only names").
- **Multi-Turn Memory:** Context-aware conversations with filter merging.
- **Plugin System:** Official support for SchoolERP, HRMS, Inventory, and Hospital domains.
- **FastAPI Integration:** Ready-to-use `get_nql_router` for rapid API deployment.
- **Explain Mode:** Plain-English matching diagnostics.
- **SQL Export Mode:** Generate SQL without execution.
- **Diagnostics:** Comprehensive schema health reporting and debug mode.

#### 🛡️ Safety & Security
- **SQL Validator:** Proactive blocking of dangerous DDL/DML commands.
- **Query Timeout:** Configurable execution limits.
- **Cost Protection:** Automatic `LIMIT 100` on wildcard queries.
- **Row Protection:** Hard cap on in-memory result processing.

#### 📈 Observability
- **Advanced Benchmarking:** Latency quantiles (P50/95/99), memory tracking, and clarification rate metrics.
- **Query Logging:** Structured execution logs for optimization.

#### ⚙️ Refactoring
- **Configuration Object:** Centralized engine management via `nql.Config`.
- **Package Rebranding:** Transition from `nlp2sql` to `nql`.
- **Public API:** Clean, simplified entry point via `nql.ERPBot`.

### [1.0.0] - 2026-06-09
- Initial release.
- Deterministic SQL generation.
- Semantic matching.
- MiniLM integration.
