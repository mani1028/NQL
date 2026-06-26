"""Schema scanning richness and value resolution."""


def test_schema_scan_metadata(nql):
    inst = nql._schema_instances["default" if "default" in nql._schema_instances
                                else list(nql._schema_instances)[0]]
    schema = inst["schema"]
    tables = {t.name: t for t in schema.tables}
    assert {"schools", "students", "fees"}.issubset(tables.keys())

    students = tables["students"]
    # Foreign key discovered.
    fk_cols = [c for c in students.columns if c.foreign_key]
    assert any("schools" in (c.foreign_key or "") for c in fk_cols)
    # Primary key flagged.
    assert any(c.primary_key for c in students.columns)


def test_profiler_row_counts(nql):
    report = nql.schema_report()
    assert report["table_count"] == 3


def test_value_resolution_join(nql):
    # Referencing a value from another table triggers a join.
    r = nql.ask("students in Greenwood school")
    assert "students" in r.sql.lower()
    # Either resolves via join to schools or filters a profiled value.
    assert r.error is None


def test_aliases_generated(nql):
    inst = list(nql._schema_instances.values())[0]
    matcher = inst["matcher"]
    names = {e["name"] for e in matcher.elements}
    # Plural/singular aliases exist for matching robustness.
    assert "school" in names or "schools" in names
