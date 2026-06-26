"""Output formats, chat commands, validator safety, and backend selection."""
from nql.semantic import get_backend, available_backends
from nql.semantic.lexical import LexicalBackend


def test_csv_output(nql):
    out = nql.csv("show schools")
    assert "name" in out and "," in out
    assert "Greenwood" in out


def test_markdown_output(nql):
    out = nql.markdown("show schools")
    assert out.startswith("|")
    assert "---" in out


def test_json_output(nql):
    out = nql.json("show schools")
    assert out.strip().startswith("[")


def test_sql_export_no_execution(nql):
    r = nql.ask("show schools", execute=False)
    assert r.sql.lower().startswith("select")
    assert r.rows == []


def test_schema_command(nql):
    r = nql.ask("/schema")
    assert "schools" in (r.formatted_answer or "")


def test_history_command(nql):
    sid = "h1"
    nql.ask("show schools", session_id=sid)
    r = nql.ask("/history", session_id=sid)
    assert "schools" in (r.formatted_answer or "").lower()


def test_validator_blocks_non_select(nql):
    inst = list(nql._schema_instances.values())[0]
    validator = inst["validator"]
    from nql.models import QueryPlan
    plan = QueryPlan(select_columns=[], tables=["schools"], joins=[])
    errors = validator.validate("DELETE FROM schools", plan)
    assert errors


def test_backend_auto_offline():
    # auto must always return a usable backend even with nothing installed.
    backend = get_backend("auto")
    assert backend.available()


def test_lexical_always_available():
    assert LexicalBackend().available() is True
    status = available_backends()
    assert status["lexical"] is True
