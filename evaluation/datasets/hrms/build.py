"""HRMS / human resources schema for evaluation."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE departments (id INTEGER PRIMARY KEY, name TEXT, location TEXT, status TEXT);
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY, name TEXT, email TEXT, department_id INTEGER REFERENCES departments(id),
            title TEXT, salary REAL, hire_date TEXT, status TEXT, gender TEXT
        );
        CREATE TABLE projects (id INTEGER PRIMARY KEY, name TEXT, department_id INTEGER REFERENCES departments(id),
            budget REAL, start_date TEXT, status TEXT);
        CREATE TABLE assignments (
            id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id),
            project_id INTEGER REFERENCES projects(id), role TEXT, hours INTEGER
        );
        CREATE TABLE leave_requests (
            id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id),
            leave_type TEXT, start_date TEXT, end_date TEXT, status TEXT
        );
        CREATE TABLE payroll (
            id INTEGER PRIMARY KEY, employee_id INTEGER REFERENCES employees(id),
            amount REAL, pay_date TEXT, status TEXT
        );
        """
    )
    conn.executemany("INSERT INTO departments(name,location,status) VALUES(?,?,?)", [
        ("Engineering", "San Francisco", "Active"), ("Sales", "New York", "Active"),
        ("HR", "Chicago", "Active"),
    ])
    conn.executemany(
        "INSERT INTO employees(name,email,department_id,title,salary,hire_date,status,gender) VALUES(?,?,?,?,?,?,?,?)",
        [
            ("Alice Chen", "alice@co.com", 1, "Engineer", 95000.0, "2021-03-01", "Active", "Female"),
            ("Bob Smith", "bob@co.com", 2, "Sales Rep", 75000.0, "2020-06-15", "Active", "Male"),
            ("Cara Jones", "cara@co.com", 1, "Senior Engineer", 120000.0, "2019-01-10", "Active", "Female"),
            ("Dan Lee", "dan@co.com", 3, "HR Manager", 85000.0, "2018-09-01", "Inactive", "Male"),
        ],
    )
    conn.executemany(
        "INSERT INTO projects(name,department_id,budget,start_date,status) VALUES(?,?,?,?,?)",
        [("Platform Rewrite", 1, 500000.0, "2024-01-01", "Active"),
         ("Q1 Sales Push", 2, 100000.0, "2024-01-15", "Active")],
    )
    conn.executemany(
        "INSERT INTO assignments(employee_id,project_id,role,hours) VALUES(?,?,?,?)",
        [(1, 1, "Developer", 40), (3, 1, "Tech Lead", 30), (2, 2, "Lead", 20)],
    )
    conn.executemany(
        "INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,status) VALUES(?,?,?,?,?)",
        [(1, "Vacation", "2024-06-01", "2024-06-07", "Approved"), (2, "Sick", "2024-03-10", "2024-03-11", "Pending")],
    )
    conn.executemany(
        "INSERT INTO payroll(employee_id,amount,pay_date,status) VALUES(?,?,?,?)",
        [(1, 7916.67, "2024-03-01", "Paid"), (2, 6250.0, "2024-03-01", "Paid"), (3, 10000.0, "2024-03-01", "Paid")],
    )
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
