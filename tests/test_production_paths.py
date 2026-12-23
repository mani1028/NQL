import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import event, text
from sqlalchemy.dialects import mysql, postgresql
from sqlalchemy.exc import OperationalError

from nql import Config, NQL
from nql.builder import SQLBuilder
from nql.models import FilterCondition, QueryPlan


def make_db(path, label):
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE records (id INTEGER PRIMARY KEY, status TEXT)")
        conn.execute("INSERT INTO records(status) VALUES (?)", (label,))
    return path


def open_bot(path, **options):
    return NQL(f"sqlite:///{path}", config=Config(semantic_backend="lexical", enable_cache=False, **options))


def test_bound_values_reserved_names_and_read_only(tmp_path):
    path = tmp_path / "report % East.db"
    value = "D'Angelo (East) -- Vintage"
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE "group" ("contact:name" TEXT)')
        conn.execute('INSERT INTO "group" VALUES (?)', (value,))
    bot = open_bot(path)
    plan = QueryPlan(
        tables=["group"], joins=[], select_columns=[{"table": "group", "column": "contact:name"}],
        filters=[FilterCondition(table="group", column="contact:name", operator="=", value=value)],
    )
    assert not bot._schema_instances["default"]["validator"].validate_plan(plan)
    statement = bot.builder.compile(plan)
    assert statement.compile().params == {"nql_value_0": value}
    assert bot.executor.execute(statement)[0] == [{"contact:name": value}]
    with bot.executor.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA query_only").scalar_one() == 1
        with pytest.raises(OperationalError):
            conn.exec_driver_sql('INSERT INTO "group" VALUES (?)', ("new value",))


@pytest.mark.parametrize("dialect,quoted", [
    (postgresql.dialect(), '"Sales"."group"'),
    (mysql.dialect(), '`Sales`.`group`'),
])
def test_dialect_compiles_qualified_relation_and_parameters(dialect, quoted):
    plan = QueryPlan(
        tables=["group"], joins=[], select_columns=[],
        filters=[FilterCondition(table="group", column="code", operator="=", value="001")],
    )
    statement = SQLBuilder(dialect).compile(plan, "Sales")
    compiled = statement.compile(dialect=dialect)
    assert f"FROM {quoted}" in str(compiled)
    assert "001" not in str(compiled)
    assert list(compiled.params.values()) == ["001"]


def test_composite_foreign_keys_join_and_exclude_on_all_columns(tmp_path):
    path = tmp_path / "composite.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE shipments (
                region INTEGER, number INTEGER, status TEXT, PRIMARY KEY (region, number)
            );
            CREATE TABLE receipts (
                region INTEGER, number INTEGER, status TEXT,
                FOREIGN KEY (region, number) REFERENCES shipments (region, number)
            );
            INSERT INTO shipments VALUES (1, 1, 'first'), (1, 2, 'second'), (2, 1, 'third');
            INSERT INTO receipts VALUES (1, 1, 'delivered');
        """)
    bot = open_bot(path)
    joins = bot._schema_instances["default"]["graph"].get_joins_for_tables({"receipts", "shipments"})
    plan = QueryPlan(tables=["shipments", "receipts"], joins=joins, select_columns=[
        {"table": "shipments", "column": "status"},
        {"table": "receipts", "column": "status"},
    ])
    rows, _ = bot.executor.execute(bot.builder.compile(plan))
    assert rows == [{"status": "first", "receipts_status": "delivered"}]
    response = bot.ask("shipments without receipts")
    assert not response.error, response.error
    assert {row["status"] for row in response.rows} == {"second", "third"}


def test_tenant_schema_and_session_are_isolated(tmp_path):
    public = make_db(tmp_path / "public.db", "Public")
    east = make_db(tmp_path / "east.db", "East")
    west = make_db(tmp_path / "west.db", "West")
    with sqlite3.connect(public) as conn:
        conn.execute("CREATE TABLE announcements (headline TEXT)")
    bot = open_bot(public, schema_resolver={"a": "east", "b": "west"}.get)

    @event.listens_for(bot.executor.engine, "connect")
    def attach_test_databases(conn, _record):
        conn.execute("ATTACH DATABASE ? AS east", (east.as_uri() + "?mode=ro",))
        conn.execute("ATTACH DATABASE ? AS west", (west.as_uri() + "?mode=ro",))

    bot.executor.engine.dispose()
    a = bot.ask("show east records", tenant_id="a", session_id="shared")
    b = bot.ask("show records", tenant_id="b", session_id="shared")
    assert [r["status"] for r in a.rows] == ["East"], a
    assert [r["status"] for r in b.rows] == ["West"], b
    assert "east.records" in a.sql
    assert "west.records" in b.sql
    assert "east" not in bot.ask("/history", tenant_id="b", session_id="shared").sql
    assert bot.ask("show announcements", tenant_id="b").error
    for question in ["show records", "/schema", "/history", "/reset"]:
        rejected = bot.ask(question, tenant_id="unknown")
        assert rejected.error and not rejected.rows and not rejected.sql

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from nql.integrations import get_nql_router

    app = FastAPI()
    app.include_router(get_nql_router(bot, tenant_dependency=lambda: "b"))
    with TestClient(app) as client:
        response = client.post("/nql/chat", json={"question": "show records"})
        assert response.json()["rows"][0]["status"] == "West"
        assert client.get("/nql/schema").json()["schema_name"] == "west"
        assert client.post("/nql/chat", json={"question": "show records", "tenant_id": "a"}).status_code == 403


def test_session_limits_preview_and_independent_queries(nql):
    sid = "bounded-session"
    assert len(nql.ask("show female students", session_id=sid).rows) == 2
    assert len(nql.ask("show students", session_id=sid).rows) == 4
    assert not nql.ask("/sql show schools", session_id=sid).rows
    assert "students" in nql.ask("/history", session_id=sid).sql
    assert not nql.ask("top 0 students").rows


def test_timeout_releases_connection_and_parallel_requests(tmp_path, monkeypatch):
    path = make_db(tmp_path / "large.db", "Ready")
    with sqlite3.connect(path) as conn:
        conn.executemany("INSERT INTO records(status) VALUES (?)", [("Ready",)] * 1000)
    bot = open_bot(path, default_limit=7, max_limit=11)
    with monkeypatch.context() as patch:
        ticks = iter([0.0, 20.0])
        patch.setattr("nql.executor.time.monotonic", lambda: next(ticks, 20.0))
        with pytest.raises(OperationalError, match="interrupted"):
            bot.executor.execute(text("SELECT COUNT(*) FROM records a CROSS JOIN records b"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(bot.ask, ["show records", "top 200 records"] * 15))
    assert all(not r.error for r in results)
    assert [len(r.rows) for r in results] == [7, 11] * 15


def test_model_normalization_adapter_and_failure(nql):
    translations = {
        "విద్యార్థుల సంఖ్య": "count students",
        "छात्रों की संख्या": "count students",
        "students entha mandi": "count students",
    }
    nql.config.question_normalizer = translations.__getitem__
    for utterance in translations:
        response = nql.ask(utterance)
        assert not response.error
        assert list(response.rows[0].values()) == [4]
    assert nql.ask("Unsupported input").error


def test_fastapi_demo_routes_and_configured_source(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from api import main

    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "engines", {})
    monkeypatch.delenv("NQL_API_KEY", raising=False)
    client = TestClient(main.app)
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/health", "/demos", "/connect", "/ask", "/plan", "/feedback", "/disconnect"
    }
    for demo in client.get("/demos").json()["demos"]:
        body = {"connection_url": demo["url"]}
        connection = client.post("/connect", json=body)
        assert connection.status_code == 200, connection.text
        schema = connection.json()["schema"]
        question = f"show {schema['tables'][0]['name']}"
        assert client.post("/plan", json={**body, "question": question}).json()["plan"]
        response = client.post("/ask", json={**body, "question": question})
        assert response.json()["rows"], response.text
        assert client.post("/disconnect", json=body).status_code == 200
    assert client.post("/connect", json={"connection_url": "unknown"}).status_code == 404
    feedback = {"question": "show records", "predicted_plan": {}, "rating": 1}
    assert client.post("/feedback", json=feedback).status_code == 403

    path = make_db(tmp_path / "approved.db", "Approved")
    monkeypatch.setenv("NQL_API_KEY", "test-key")
    monkeypatch.setenv("NQL_DATA_SOURCES", json.dumps({"store": f"sqlite:///{path}"}))
    source = {"connection_url": "store"}
    assert client.post("/connect", json=source).status_code == 401
    headers = {"Authorization": "Bearer test-key"}
    response = client.post("/connect", json=source, headers=headers)
    assert response.status_code == 200 and not response.json().get("resolved_url")
    assert client.post("/feedback", json=feedback, headers=headers).status_code == 200
    assert (tmp_path / "feedback_inbox.jsonl").exists()
    assert client.post("/disconnect", json=source, headers=headers).status_code == 200


def test_mounted_router_uses_authenticated_tenant(nql):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from nql.integrations.fastapi import get_nql_router

    app = FastAPI()
    app.include_router(get_nql_router(nql))
    client = TestClient(app)
    assert client.post("/nql/chat", json={"question": "show students"}).json()["rows"]
    assert client.post("/nql/chat", json={"question": "show students", "tenant_id": "other"}).status_code == 403
    assert client.get("/nql/schema", params={"schema_name": "other"}).status_code == 403
    assert client.get("/nql/report").json()["schema"]["table_count"] > 0


def test_offline_normalizer_understands_configured_terms(nql):
    from nql.language import QuestionNormalizer

    normalizer = QuestionNormalizer({"విద్యార్థుల": "students", "छात्रों": "students"})
    nql.config.question_normalizer = normalizer
    for question in (
        "count students", "విద్యార్థుల సంఖ్య", "छात्रों की संख्या", "students entha mandi"
    ):
        response = nql.ask(question)
        assert not response.error, response.error
        assert list(response.rows[0].values()) == [4]
    for question in (
        "students with marks over 80", "students marks 80 కంటే ఎక్కువ",
        "students marks 80 से अधिक", "students marks 80 kanna ekkuva"
    ):
        response = nql.ask(question)
        assert not response.error, response.error
        assert {row["name"] for row in response.rows} == {"Alice", "Charlie", "Diana"}
    assert normalizer('show students with status "कुल"') == 'show students with status "कुल"'


def test_aggregate_stays_with_entity_even_if_other_table_has_exact_measure(tmp_path):
    from evaluation.datasets.accounting.build import build

    bot = NQL(build(tmp_path / "accounting.db"), config=Config(semantic_backend="lexical", enable_cache=False))
    result = bot.ask("total invoice amount")
    assert not result.error, result.error
    assert list(result.rows[0].values()) == [2300]


def test_registered_plugin_refreshes_existing_schema(nql):
    from nql.plugins import SchoolERPPlugin

    nql.register_plugin(SchoolERPPlugin())
    assert len(nql.ask("show pupils").rows) == 4


def test_typed_dates_use_half_open_ranges_and_require_an_unambiguous_column(tmp_path):
    path = tmp_path / "dates.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE bookings (id INTEGER PRIMARY KEY, booked_on DATETIME, cancelled_on DATE);
            INSERT INTO bookings VALUES (1, '2026-11-28 23:59:59', NULL);
            INSERT INTO bookings VALUES (2, '2026-11-29 00:00:00', NULL);
        """)
    bot = open_bot(path)
    response = bot.ask("show bookings booked on 2026-11-28")
    assert not response.error, response.error
    assert [row["id"] for row in response.rows] == [1]
    response = bot.ask("show bookings on 2026-11-28")
    assert response.error and not response.sql
    response = bot.ask("show bookings booked on 2026-02-31")
    assert response.error == "The requested date is invalid."


def test_joined_count_counts_primary_entities_and_respects_numeric_ranges(tmp_path):
    path = tmp_path / "counts.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE shipments (id INTEGER PRIMARY KEY, weight INTEGER);
            CREATE TABLE receipts (id INTEGER PRIMARY KEY, shipment_id INTEGER REFERENCES shipments(id), status TEXT);
            INSERT INTO shipments VALUES (1, 15), (2, 25), (3, 35);
            INSERT INTO receipts VALUES (1, 1, 'Delivered'), (2, 1, 'Delivered'), (3, 2, 'Pending');
        """)
    bot = open_bot(path)
    response = bot.ask("count shipments with delivered receipts")
    assert not response.error, response.error
    assert list(response.rows[0].values()) == [1]
    response = bot.ask("show shipments with weight between 10 and 30")
    assert not response.error, response.error
    assert {row["id"] for row in response.rows} == {1, 2}


def test_exclusion_does_not_treat_without_as_an_employee_id(tmp_path):
    path = tmp_path / "employee_attendance.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE employees (employee_id VARCHAR PRIMARY KEY, emp_name VARCHAR);
            CREATE TABLE attendance (
                id INTEGER PRIMARY KEY, employee_id VARCHAR REFERENCES employees(employee_id)
            );
            INSERT INTO employees VALUES ('EMP-1', 'Example A'), ('EMP-2', 'Example B');
            INSERT INTO attendance VALUES (1, 'EMP-1'), (2, 'EMP-1');
        """)
    bot = open_bot(path)
    for question in ("employees without attendance", "Which employees have no attendance records?"):
        response = bot.ask(question)
        assert not response.error, response.error
        assert "NOT EXISTS" in response.sql
        assert [row["employee_id"] for row in response.rows] == ["EMP-2"]

    for question, expected in (
        ("How many employees have attendance records?", 1),
        ("How many employees have no attendance records?", 1),
        ("Count employees with attendance", 1),
        ("Count attendance", 2),
    ):
        response = bot.ask(question)
        assert not response.error, response.error
        assert list(response.rows[0].values()) == [expected]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How much was paid in fees?", [9000]),
        ("Show students with marks >= 90", ["Alice", "Diana"]),
        ("Show students with marks>=90", ["Alice", "Diana"]),
        ("Give me 2 students", ["Alice", "Bob"]),
        ("Show students with marks != 85", ["Alice", "Bob", "Diana"]),
        ("Show students with marks >= 85 and id < 3", ["Alice"]),
        ("List students ordered by marks descending", ["Diana", "Alice", "Charlie", "Bob"]),
    ],
)
def test_everyday_questions_return_expected_answers(nql, question, expected):
    response = nql.ask(question)
    assert not response.error, response.error
    values = [row.get("name", next(iter(row.values()))) for row in response.rows]
    assert values == expected


def test_or_and_grouped_count_queries_return_expected_results(nql):
    or_resp = nql.ask("Show students with marks over 90 or below 80")
    assert not or_resp.error, or_resp.error
    assert "OR" in or_resp.sql.upper()
    assert {row["name"] for row in or_resp.rows} == {"Alice", "Bob", "Diana"}

    grp_resp = nql.ask("Count students by school")
    assert not grp_resp.error, grp_resp.error
    assert "GROUP BY" in grp_resp.sql.upper()
    counts = {row["name"]: list(row.values())[-1] for row in grp_resp.rows}
    assert counts == {"Greenwood": 2, "Riverside": 2}


@pytest.mark.parametrize(
    "question",
    [
        "Show students with no grades above 90",
        "Show no students",
        "Show schools in Atlantis",
        "List students ordered by popularity",
    ],
)
def test_unresolved_filters_do_not_return_misleading_results(nql, question):
    response = nql.ask(question)
    assert response.error and not response.sql and not response.rows
