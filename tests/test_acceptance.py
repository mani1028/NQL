"""Release acceptance suite — honest, labeled expectations.

Run: pytest tests/test_acceptance.py -v

Categories:
  must_pass   — core correctness; release blocker if failing
  should_pass — important but known gaps acceptable pre-1.0
  clarify     — should return clarification, not guess
"""
import sqlite3
import pytest
from nql import NQL, Config


def _school_db(path):
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE schools (id INTEGER PRIMARY KEY, name TEXT, city TEXT, status TEXT, opened_year INTEGER);
    CREATE TABLE directors (id INTEGER PRIMARY KEY, name TEXT, school_id INTEGER REFERENCES schools(id));
    CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT, gender TEXT, marks INTEGER, school_id INTEGER REFERENCES schools(id));
    CREATE TABLE fees (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id), amount INTEGER, status TEXT);
    CREATE TABLE attendance (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id), date TEXT, present INTEGER);
    """)
    conn.executemany("INSERT INTO schools(name,city,status,opened_year) VALUES(?,?,?,?)",[
        ("Greenwood","Hyderabad","Active",2020),("Riverside","Mumbai","Active",2023)])
    conn.executemany("INSERT INTO directors(name,school_id) VALUES(?,?)",[("Alice Dir",1),("Bob Dir",2)])
    conn.executemany("INSERT INTO students(name,gender,marks,school_id) VALUES(?,?,?,?)",[
        ("S1","Female",90,1),("S2","Male",70,1),("S3","Female",85,2)])
    conn.executemany("INSERT INTO fees(student_id,amount,status) VALUES(?,?,?)",[(1,5000,"Paid"),(2,5000,"Pending")])
    conn.executemany("INSERT INTO attendance(student_id,date,present) VALUES(?,?,?)",[(1,"2024-01-01",1)])
    conn.commit()
    conn.close()


@pytest.fixture
def school_nql(tmp_path):
    p = str(tmp_path / "acceptance.db")
    _school_db(p)
    return NQL(f"sqlite:///{p}", config=Config(semantic_backend="lexical", enable_cache=False))


# --- must_pass: basic entity / projection / filter / count / limit ---

@pytest.mark.parametrize("question,check", [
    ("show schools", lambda sql: "schools" in sql and "select" in sql),
    ("show school names", lambda sql: "schools.name" in sql),
    ("director names", lambda sql: "directors.name" in sql),
    ("schools in hyderabad", lambda sql: "hyderabad" in sql.lower()),
    ("top 10 schools", lambda sql: "limit 10" in sql.lower()),
    ("count schools", lambda sql: "count(" in sql.lower()),
])
def test_must_pass_core(school_nql, question, check):
    r = school_nql.ask(question)
    assert r.error is None, r.error
    assert check(r.sql.lower())


def test_must_pass_explain_structure(school_nql):
    r = school_nql.ask("show school names", explain=True, execute=False)
    assert r.explanation
    assert "Primary entity" in r.explanation
    assert r.plan_trace
    assert r.plan_trace.get("primary_entity") == "schools"


def test_must_pass_no_guess_on_nonsense(school_nql):
    r = school_nql.ask("what is the weather like today")
    assert r.error is not None or r.clarification


# --- should_pass: joins, aggregates, comparisons, anti-joins ---

def test_should_pass_year_filter(school_nql):
    r = school_nql.ask("schools opened after 2022")
    assert "2022" in r.sql or "opened_year" in r.sql


def test_should_pass_average_fees(school_nql):
    r = school_nql.ask("average fees")
    assert r.error is None
    assert "avg(" in r.sql.lower()
    assert "avg(*)" not in r.sql.lower()


def test_should_pass_multi_table_join(school_nql):
    r = school_nql.ask("show directors with schools")
    assert "join" in r.sql.lower()
    assert "directors" in r.sql.lower() and "schools" in r.sql.lower()


def test_should_pass_without_antijoin(school_nql):
    r = school_nql.ask("students without attendance")
    assert "students" in r.sql.lower()
    assert "not exists" in r.sql.lower() or "attendance" in r.sql.lower()
