"""CRM schema for evaluation."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT, industry TEXT, city TEXT);
        CREATE TABLE contacts (id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
            company_id INTEGER REFERENCES companies(id), status TEXT);
        CREATE TABLE deals (id INTEGER PRIMARY KEY, title TEXT, amount REAL, stage TEXT,
            contact_id INTEGER REFERENCES contacts(id));
        CREATE TABLE activities (id INTEGER PRIMARY KEY, contact_id INTEGER REFERENCES contacts(id),
            type TEXT, notes TEXT, activity_date TEXT);
        """
    )
    conn.executemany("INSERT INTO companies(name,industry,city) VALUES(?,?,?)", [
        ("Acme Corp", "Tech", "San Francisco"), ("Globex", "Finance", "New York"),
    ])
    conn.executemany("INSERT INTO contacts(name,email,phone,company_id,status) VALUES(?,?,?,?,?)", [
        ("John Doe", "john@acme.com", "555-0100", 1, "Active"),
        ("Jane Smith", "jane@globex.com", "555-0200", 2, "Lead"),
        ("Bob Wilson", "bob@acme.com", "555-0300", 1, "Active"),
    ])
    conn.executemany("INSERT INTO deals(title,amount,stage,contact_id) VALUES(?,?,?,?)", [
        ("Enterprise License", 50000.0, "Closed", 1),
        ("Pilot Program", 5000.0, "Proposal", 2),
    ])
    conn.executemany("INSERT INTO activities(contact_id,type,notes,activity_date) VALUES(?,?,?,?)", [
        (1, "Call", "Discovery call", "2024-01-10"),
        (2, "Email", "Sent proposal", "2024-02-01"),
    ])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
