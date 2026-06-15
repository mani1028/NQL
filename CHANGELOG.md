# Changelog - NQL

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
