"""Accounting / finance schema for evaluation."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, type TEXT, balance REAL, status TEXT);
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY, account_id INTEGER REFERENCES accounts(id),
            amount REAL, txn_date TEXT, category TEXT, description TEXT, status TEXT
        );
        CREATE TABLE invoices (
            id INTEGER PRIMARY KEY, account_id INTEGER REFERENCES accounts(id),
            total REAL, due_date TEXT, status TEXT, issued_date TEXT
        );
        CREATE TABLE vendors (id INTEGER PRIMARY KEY, name TEXT, city TEXT, country TEXT, status TEXT);
        CREATE TABLE payments (
            id INTEGER PRIMARY KEY, invoice_id INTEGER REFERENCES invoices(id),
            vendor_id INTEGER REFERENCES vendors(id), amount REAL, payment_date TEXT
        );
        CREATE TABLE budgets (
            id INTEGER PRIMARY KEY, department TEXT, amount REAL, year INTEGER, status TEXT
        );
        """
    )
    conn.executemany("INSERT INTO accounts(name,type,balance,status) VALUES(?,?,?,?)", [
        ("Cash", "Asset", 50000.0, "Active"), ("Revenue", "Income", 120000.0, "Active"),
        ("Expenses", "Expense", 45000.0, "Active"),
    ])
    conn.executemany(
        "INSERT INTO transactions(account_id,amount,txn_date,category,description,status) VALUES(?,?,?,?,?,?)",
        [
            (1, 500.0, "2024-01-15", "Sales", "Payment received", "Posted"),
            (3, 200.0, "2024-02-01", "Office", "Supplies", "Posted"),
            (2, 1500.0, "2024-03-10", "Sales", "Invoice paid", "Pending"),
        ],
    )
    conn.executemany(
        "INSERT INTO invoices(account_id,total,due_date,status,issued_date) VALUES(?,?,?,?,?)",
        [(1, 1500.0, "2024-04-01", "Open", "2024-03-01"), (2, 800.0, "2024-04-15", "Paid", "2024-03-15")],
    )
    conn.executemany("INSERT INTO vendors(name,city,country,status) VALUES(?,?,?,?)", [
        ("Office Depot", "Chicago", "USA", "Active"), ("Cloud Services Inc", "Austin", "USA", "Active"),
    ])
    conn.executemany(
        "INSERT INTO payments(invoice_id,vendor_id,amount,payment_date) VALUES(?,?,?,?)",
        [(1, 1, 500.0, "2024-03-05"), (2, 2, 800.0, "2024-03-20")],
    )
    conn.executemany("INSERT INTO budgets(department,amount,year,status) VALUES(?,?,?,?)", [
        ("Engineering", 200000.0, 2024, "Approved"), ("Marketing", 80000.0, 2024, "Approved"),
    ])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
