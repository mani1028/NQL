"""School ERP schema for evaluation."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE schools (id INTEGER PRIMARY KEY, name TEXT, city TEXT, status TEXT, opened_year INTEGER);
        CREATE TABLE directors (id INTEGER PRIMARY KEY, name TEXT, school_id INTEGER REFERENCES schools(id));
        CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT, father_name TEXT, email TEXT,
            gender TEXT, marks INTEGER, school_id INTEGER REFERENCES schools(id));
        CREATE TABLE fees (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
            amount INTEGER, status TEXT);
        CREATE TABLE attendance (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
            date TEXT, present INTEGER);
        """
    )
    conn.executemany("INSERT INTO schools(name,city,status,opened_year) VALUES(?,?,?,?)", [
        ("Greenwood", "Hyderabad", "Active", 2020),
        ("Riverside", "Mumbai", "Active", 2023),
        ("Hillside", "Pune", "Inactive", 2018),
    ])
    conn.executemany("INSERT INTO directors(name,school_id) VALUES(?,?)", [
        ("Alice Dir", 1), ("Bob Dir", 2),
    ])
    conn.executemany(
        "INSERT INTO students(name,father_name,email,gender,marks,school_id) VALUES(?,?,?,?,?,?)",
        [
            ("S1", "F1", "s1@x.com", "Female", 92, 1),
            ("S2", "M1", "s2@x.com", "Male", 75, 1),
            ("S3", "F2", "s3@x.com", "Female", 85, 2),
        ],
    )
    conn.executemany("INSERT INTO fees(student_id,amount,status) VALUES(?,?,?)", [
        (1, 5000, "Paid"), (2, 5000, "Pending"), (3, 4000, "Paid"),
    ])
    conn.executemany("INSERT INTO attendance(student_id,date,present) VALUES(?,?,?)", [
        (1, "2024-01-01", 1),
    ])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
