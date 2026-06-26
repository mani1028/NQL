"""Projection ranking, joins, plugins, tenant resolution."""
from unittest.mock import MagicMock

from nql import NQL, ERPBot, Config
from nql.models import DatabaseSchema


def test_projection_ranking(nql):
    r = nql.ask("show names of students")
    assert "students.name" in r.sql
    assert "father_name" not in r.sql


def test_specific_projection(nql):
    r = nql.ask("show father names of students")
    assert "father_name" in r.sql


def test_email_projection(nql):
    r = nql.ask("student emails")
    assert "email" in r.sql.lower()
    assert "father_name" not in r.sql.lower()


def test_join_when_two_entities(nql):
    r = nql.ask("students with pending fees")
    assert "join" in r.sql.lower()
    assert "fees" in r.sql.lower()
    assert "students" in r.sql.lower()


def test_no_unnecessary_join(nql):
    r = nql.ask("show schools")
    assert "join" not in r.sql.lower()


def test_plugin_synonyms():
    """Domain synonyms are opt-in via plugins (pupil -> students)."""
    import os, sqlite3, tempfile

    path = tempfile.mktemp(suffix=".db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO students(name) VALUES ('Alice')")
    conn.commit()
    conn.close()

    from nql.plugins import SchoolERPPlugin
    cfg = Config(semantic_backend="lexical", enable_cache=False, plugins=[SchoolERPPlugin()])
    bot = NQL(f"sqlite:///{path}", config=cfg)
    r = bot.ask("show pupils")
    assert "students" in r.sql.lower()
    os.remove(path)


def test_tenant_isolation_logic():
    def resolver(tenant_id: str) -> str:
        return f"school_{tenant_id}"

    config = Config(schema_resolver=resolver, enable_cache=False, semantic_backend="lexical")
    bot = ERPBot("sqlite:///:memory:", config=config)

    bot.scanner.scan = MagicMock(return_value=DatabaseSchema(tables=[], schema_name="mocked"))
    bot.scanner.get_schema_hash = MagicMock(return_value="abc")

    bot.ask("show students", tenant_id="42")
    assert "school_42" in bot._schema_instances
    assert bot.scanner.scan.called
