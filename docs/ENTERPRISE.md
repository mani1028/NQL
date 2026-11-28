# NQL deployment and integrations

## Tenant routing and read-only access

Configure `schema_resolver` with trusted tenant-to-schema mappings. Requests with
an unknown tenant return an error. Each tenant has its own schema, profile,
semantic index and conversation history. A query uses the resolved schema for
every table, including joins and exclusions. Include only approved tables or
views in that schema and connect with a dedicated least-privilege database role.

Use `get_nql_router(db, tenant_dependency=...)` when integrating with an
authenticated FastAPI app. The dependency supplies the authorized tenant ID. The
`/nql/schema` and `/nql/report` routes report that tenant's schema. Read the
[README](../README.md) for standalone service setup.

## Query planning and feedback

- Use `db.plan(question, tenant_id=...)` to inspect a plan and
  `db.ask(question, ..., explain=True)` to request its explanation and run it.
- Configure business aliases with `Config.plugins` or `db.register_plugin()`.
  Join planning follows declared in-schema foreign keys, including composite keys.
- Use `query_timeout`, `default_limit`, `max_limit`, and `max_rows_per_query` to
  bound query execution. Set `enable_profiler=False` if the application should
  avoid sampling data values and calculating column ranges.
- Collect human-reviewed feedback in the authenticated standalone HTTP service.
  Submissions go to `feedback_inbox.jsonl` under `NQL_DATA_DIR`. Review and approve
  corrections before importing them into a training pipeline.

## Release checks

```bash
python -m pytest
python -m evaluation.report --execute --ci --min-accuracy 0.90
python -m evaluation.reports.capabilities
python -m build
```

The corpus evaluation checks expected SQL fragments and executes the generated
SELECT against seeded data. Correct result contents are checked in the targeted
SQLite regression tests. Run PostgreSQL and MySQL integration tests in the target
environment before rollout.
