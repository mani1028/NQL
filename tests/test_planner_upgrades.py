"""Comprehensive unit & integration tests for NQL v3.1 upgrades:
- GROUP BY & HAVING
- OR & IN filter groups
- Negation (not / NOT IN / inverted comparisons / except) + NOT EXISTS preservation
- Offline singularisation edge cases
- Tightened _pick_numeric_column
- Relative dates (quarters, rolling days/months, Q1-Q4, Month YYYY)
- 'Did you mean' refusal hints
- RulePlanner canonical class + MLPlanner alias
- ChatResponse.ml_metadata & FeedbackManager persistence
- SQL-injection & validator safety invariants for new clauses
"""

import datetime
import sqlite3
import pytest

from nql import NQL, Config
from nql.builder import SQLBuilder
from nql.date_resolver import DateResolver
from nql.enterprise.learning import FeedbackManager
from nql.ml_planner import MLPlanner, RulePlanner as ShimRulePlanner
from nql.models import FilterCondition, FilterGroup, HavingCondition, QueryPlan
from nql.rule_planner import RulePlanner
from nql.text_utils import singularize, word_forms
from nql.validator import SQLValidator


@pytest.fixture
def rich_db(tmp_path):
    """Multi-table SQLite database covering grades, statuses, countries, categories, and dates."""
    db_path = tmp_path / "rich.db"
    conn = sqlite3.connect(db_path)
    conn.executescript('''
        CREATE TABLE schools (id INTEGER PRIMARY KEY, name TEXT, city TEXT);
        CREATE TABLE students (
            id INTEGER PRIMARY KEY, name TEXT, gender TEXT, grade TEXT,
            marks INTEGER, school_id INTEGER REFERENCES schools(id)
        );
        CREATE TABLE attendance (
            id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
            attended_date TEXT, status TEXT
        );
        CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE products (
            id INTEGER PRIMARY KEY, name TEXT, price REAL,
            category_id INTEGER REFERENCES categories(id)
        );
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, country TEXT);
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
            status TEXT, amount REAL, month TEXT, order_date TEXT
        );

        INSERT INTO schools VALUES (1, 'Greenwood', 'Hyderabad'), (2, 'Riverside', 'Bengaluru');
        INSERT INTO students VALUES
            (1, 'Alice', 'Female', 'A', 92, 1),
            (2, 'Bob', 'Male', 'B', 74, 1),
            (3, 'Charlie', 'Male', 'C', 85, 1),
            (4, 'Diana', 'Female', 'A', 96, 2),
            (5, 'Evan', 'Male', 'B', 60, 2);
        INSERT INTO attendance VALUES (1, 1, '2026-12-20', 'Present'), (2, 2, '2026-12-20', 'Present');

        INSERT INTO categories VALUES (1, 'Electronics'), (2, 'Books'), (3, 'Toys');
        INSERT INTO products VALUES
            (1, 'Laptop', 900.0, 1),
            (2, 'Headphones', 120.0, 1),
            (3, 'Novel', 15.0, 2),
            (4, 'Guide', 25.0, 2),
            (5, 'Puzzle', 30.0, 3);

        INSERT INTO customers VALUES
            (1, 'Asha', 'India'),
            (2, 'Ben', 'USA'),
            (3, 'Chloe', 'UK'),
            (4, 'Dev', 'India');
        INSERT INTO orders VALUES
            (1, 1, 'pending', 100.0, 'Jan', '2026-01-15'),
            (2, 2, 'shipped', 250.0, 'Jan', '2026-01-20'),
            (3, 3, 'cancelled', 50.0, 'Feb', '2026-02-10'),
            (4, 4, 'shipped', 300.0, 'Feb', '2026-02-18');
    ''')
    conn.commit()
    conn.close()
    bot = NQL(
        f"sqlite:///{db_path}",
        config=Config(semantic_backend="lexical", cache_dir=str(tmp_path / "cache")),
    )
    yield bot
    bot.close()


def test_group_by_related_table_count(rich_db):
    r = rich_db.ask("count students per school")
    assert r.error is None, r.error
    assert "GROUP BY" in r.sql.upper()
    counts = {row["name"]: list(row.values())[-1] for row in r.rows}
    assert counts == {"Greenwood": 3, "Riverside": 2}


def test_group_by_column_average(rich_db):
    r = rich_db.ask("average marks by grade")
    assert r.error is None, r.error
    assert "GROUP BY" in r.sql.upper() and "AVG(" in r.sql.upper()
    by_grade = {row["grade"]: round(list(row.values())[-1], 1) for row in r.rows}
    assert by_grade == {"A": 94.0, "B": 67.0, "C": 85.0}


def test_group_by_column_sum_and_month(rich_db):
    r1 = rich_db.ask("sum of order amount grouped by status")
    assert r1.error is None, r1.error
    assert "GROUP BY" in r1.sql.upper() and "SUM(" in r1.sql.upper()
    totals = {row["status"]: list(row.values())[-1] for row in r1.rows}
    assert totals == {"pending": 100.0, "shipped": 550.0, "cancelled": 50.0}

    r2 = rich_db.ask("total amount per month")
    assert r2.error is None, r2.error
    by_month = {row["month"]: list(row.values())[-1] for row in r2.rows}
    assert by_month == {"Jan": 350.0, "Feb": 350.0}


def test_having_natural_count_and_avg(rich_db):
    r1 = rich_db.ask("schools with more than 2 students")
    assert r1.error is None, r1.error
    assert "GROUP BY" in r1.sql.upper() and "HAVING" in r1.sql.upper()
    assert [row["name"] for row in r1.rows] == ["Greenwood"]

    r2 = rich_db.ask("categories with average price over 50")
    assert r2.error is None, r2.error
    assert "GROUP BY" in r2.sql.upper() and "HAVING" in r2.sql.upper()
    assert [row["name"] for row in r2.rows] == ["Electronics"]


def test_having_explicit_clause(rich_db):
    r = rich_db.ask("count students per school having count > 2")
    assert r.error is None, r.error
    assert "HAVING" in r.sql.upper()
    assert [row["name"] for row in r.rows] == ["Greenwood"]


def test_or_numeric_comparisons(rich_db):
    r = rich_db.ask("students with marks over 90 or below 75")
    assert r.error is None, r.error
    assert "OR" in r.sql.upper()
    assert {row["name"] for row in r.rows} == {"Alice", "Bob", "Diana", "Evan"}


def test_in_and_value_or_filters(rich_db):
    r1 = rich_db.ask("students in grade A or B")
    assert r1.error is None, r1.error
    assert "IN (" in r1.sql.upper()
    assert {row["name"] for row in r1.rows} == {"Alice", "Bob", "Diana", "Evan"}

    r2 = rich_db.ask("customers from India or USA")
    assert r2.error is None, r2.error
    assert {row["name"] for row in r2.rows} == {"Asha", "Ben", "Dev"}

    r3 = rich_db.ask("orders with status pending or shipped")
    assert r3.error is None, r3.error
    assert {row["id"] for row in r3.rows} == {1, 2, 4}

    r4 = rich_db.ask("orders with status in (pending, cancelled)")
    assert r4.error is None, r4.error
    assert {row["id"] for row in r4.rows} == {1, 3}


def test_negation_filters(rich_db):
    r1 = rich_db.ask("students not in grade A")
    assert r1.error is None, r1.error
    assert {row["name"] for row in r1.rows} == {"Bob", "Charlie", "Evan"}

    r2 = rich_db.ask("students not in grade A or B")
    assert r2.error is None, r2.error
    assert "NOT IN" in r2.sql.upper()
    assert {row["name"] for row in r2.rows} == {"Charlie"}

    r3 = rich_db.ask("orders with status not cancelled")
    assert r3.error is None, r3.error
    assert {row["id"] for row in r3.rows} == {1, 2, 4}

    r4 = rich_db.ask("customers not from USA")
    assert r4.error is None, r4.error
    assert {row["name"] for row in r4.rows} == {"Asha", "Chloe", "Dev"}

    r5 = rich_db.ask("students with marks not over 85")
    assert r5.error is None, r5.error
    assert {row["name"] for row in r5.rows} == {"Bob", "Charlie", "Evan"}

    r6 = rich_db.ask("students except female")
    assert r6.error is None, r6.error
    assert {row["name"] for row in r6.rows} == {"Bob", "Charlie", "Evan"}


def test_without_antijoin_still_works(rich_db):
    r = rich_db.ask("students without attendance")
    assert r.error is None, r.error
    assert "NOT EXISTS" in r.sql.upper()
    assert {row["name"] for row in r.rows} == {"Charlie", "Diana", "Evan"}


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("address", "address"),
        ("addresses", "address"),
        ("status", "status"),
        ("statuses", "status"),
        ("categories", "category"),
        ("companies", "company"),
        ("boxes", "box"),
        ("classes", "class"),
        ("class", "class"),
        ("buses", "bus"),
        ("people", "person"),
        ("children", "child"),
        ("movies", "movie"),
        ("students", "student"),
    ],
)
def test_singularize_edge_cases(word, expected):
    assert singularize(word) == expected
    assert expected in word_forms(word)


def test_pick_numeric_column_does_not_guess_unrelated_column_on_hint_miss(rich_db):
    planner = rich_db._schema_instances["default"]["planner"]
    assert planner._pick_numeric_column("students", hint="marks") == "marks"
    assert planner._pick_numeric_column("students", hint="nonexistent_metric") is None


def test_relative_date_resolution():
    ref = datetime.date(2026, 4, 15)  # Q2 2026
    assert DateResolver.resolve("orders this quarter", today=ref) == ("2026-04-01", "2026-06-30", "this quarter")
    assert DateResolver.resolve("orders last quarter", today=ref) == ("2026-01-01", "2026-03-31", "last quarter")
    assert DateResolver.resolve("orders last year", today=ref) == ("2025-01-01", "2025-12-31", "last year")
    assert DateResolver.resolve("orders last 7 days", today=ref) == ("2026-04-09", "2026-04-15", "last 7 days")
    assert DateResolver.resolve("orders past 3 months", today=ref) == ("2026-01-15", "2026-04-15", "past 3 months")
    assert DateResolver.resolve("orders in Q1 2025", today=ref) == ("2025-01-01", "2025-03-31", "q1 2025")
    assert DateResolver.resolve("orders in Feb 2026", today=ref) == ("2026-02-01", "2026-02-28", "feb 2026")


def test_refusal_includes_did_you_mean_and_table_hints(rich_db):
    r = rich_db.ask("show unicorns")
    assert r.error is not None
    assert "Available tables:" in r.error
    assert "Try patterns like" in r.error


def test_rule_planner_canonical_and_ml_planner_alias(rich_db):
    assert MLPlanner is RulePlanner
    assert ShimRulePlanner is RulePlanner
    assert isinstance(rich_db._schema_instances["default"]["planner"], RulePlanner)


def test_chat_response_preserves_ml_metadata_in_debug_mode(rich_db):
    r_normal = rich_db.ask("show students", debug=False)
    assert r_normal.ml_metadata is None
    r_debug = rich_db.ask("show students", debug=True)
    assert isinstance(r_debug.ml_metadata, dict)
    assert r_debug.ml_metadata.get("query_intent") == "list"


def test_feedback_manager_persists_and_loads(tmp_path):
    fb_file = tmp_path / "feedback.jsonl"
    mgr = FeedbackManager(str(fb_file))
    mgr.record_feedback("count students per school", {"action": "COUNT"}, {"note": "ok"}, rating=1)
    entries = mgr.load_feedback()
    assert len(entries) == 1
    assert entries[0]["question"] == "count students per school"
    assert entries[0]["rating"] == 1


def test_validator_rejects_invalid_in_filter_groups_and_having(rich_db):
    schema = rich_db._schema_instances["default"]["schema"]
    validator = SQLValidator(schema)

    bad_in = QueryPlan(
        tables=["students"],
        select_columns=[{"table": "students", "column": "*", "agg": None}],
        joins=[],
        filters=[FilterCondition(table="students", column="grade", operator="IN", value=[])],
    )
    assert validator.validate_plan(bad_in)

    bad_grp = QueryPlan(
        tables=["students"],
        select_columns=[{"table": "students", "column": "*", "agg": None}],
        joins=[],
        filter_groups=[FilterGroup(logic="XOR", conditions=[
            FilterCondition(table="students", column="grade", operator="=", value="A")
        ])],
    )
    assert validator.validate_plan(bad_grp)

    bad_having = QueryPlan(
        tables=["students"],
        select_columns=[{"table": "students", "column": "*", "agg": None}],
        joins=[],
        having=[HavingCondition(agg="COUNT", table="students", column="*", operator=">", value=2)],
    )
    assert validator.validate_plan(bad_having)

    inj_val = "A'); DROP TABLE students; --"
    plan = QueryPlan(
        tables=["students"],
        select_columns=[{"table": "students", "column": "*", "agg": None}],
        joins=[],
        filters=[FilterCondition(table="students", column="grade", operator="IN", value=[inj_val, "B"])],
    )
    assert not validator.validate_plan(plan)
    stmt = SQLBuilder().compile(plan)
    assert "DROP TABLE" not in str(stmt)
    assert ":nql_value_0" in str(stmt) and ":nql_value_1" in str(stmt)
