import os
import sqlite3
import tempfile

import pytest

from nql import NQL, Config


def _build_db(path: str) -> None:
    if os.path.exists(path):
        os.remove(path)
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE schools (
            id INTEGER PRIMARY KEY, name TEXT, city TEXT, status TEXT
        );
        CREATE TABLE students (
            id INTEGER PRIMARY KEY, name TEXT, father_name TEXT, email TEXT,
            phone TEXT, gender TEXT, marks INTEGER,
            school_id INTEGER REFERENCES schools(id)
        );
        CREATE TABLE fees (
            id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
            amount INTEGER, status TEXT
        );
        """
    )
    cur.executemany(
        "INSERT INTO schools(name, city, status) VALUES (?,?,?)",
        [("Greenwood", "Delhi", "Active"),
         ("Riverside", "Mumbai", "Inactive"),
         ("Hillside", "Pune", "Active")],
    )
    cur.executemany(
        "INSERT INTO students(name, father_name, email, phone, gender, marks, school_id) "
        "VALUES (?,?,?,?,?,?,?)",
        [("Alice", "John", "alice@x.com", "111", "Female", 92, 1),
         ("Bob", "Mike", "bob@x.com", "222", "Male", 75, 1),
         ("Charlie", "Dave", "charlie@x.com", "333", "Male", 85, 2),
         ("Diana", "Sam", "diana@x.com", "444", "Female", 95, 2)],
    )
    cur.executemany(
        "INSERT INTO fees(student_id, amount, status) VALUES (?,?,?)",
        [(1, 5000, "Paid"), (2, 5000, "Pending"), (3, 4000, "Paid"), (4, 6000, "Pending")],
    )
    conn.commit()
    conn.close()


@pytest.fixture
def db_url(tmp_path):
    path = str(tmp_path / "nql_test.db")
    _build_db(path)
    return f"sqlite:///{path}"


@pytest.fixture
def nql(tmp_path, db_url):
    # Force offline lexical backend and isolate the cache per test.
    cfg = Config(semantic_backend="lexical", cache_dir=str(tmp_path / "cache"))
    return NQL(db_url, config=cfg)
