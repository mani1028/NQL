"""Chinook-style music store schema (subset, offline, no download required)."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE artists (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL
        );
        CREATE TABLE albums (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL,
            artist_id INTEGER REFERENCES artists(id)
        );
        CREATE TABLE tracks (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL,
            album_id INTEGER REFERENCES albums(id),
            genre TEXT, unit_price REAL, milliseconds INTEGER
        );
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT,
            country TEXT, city TEXT, email TEXT
        );
        CREATE TABLE invoices (
            id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
            invoice_date TEXT, total REAL
        );
        CREATE TABLE invoice_lines (
            id INTEGER PRIMARY KEY, invoice_id INTEGER REFERENCES invoices(id),
            track_id INTEGER REFERENCES tracks(id), unit_price REAL, quantity INTEGER
        );
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT,
            title TEXT, city TEXT
        );
        """
    )
    conn.executemany("INSERT INTO artists(name) VALUES(?)", [
        ("AC/DC",), ("Metallica",), ("Queen",), ("Beatles",),
    ])
    conn.executemany("INSERT INTO albums(title, artist_id) VALUES(?,?)", [
        ("High Voltage", 1), ("Master of Puppets", 2), ("News of the World", 3),
    ])
    conn.executemany(
        "INSERT INTO tracks(name, album_id, genre, unit_price, milliseconds) VALUES(?,?,?,?,?)",
        [
            ("Thunderstruck", 1, "Rock", 0.99, 292000),
            ("Battery", 2, "Metal", 1.29, 312000),
            ("Bohemian Rhapsody", 3, "Rock", 1.29, 354000),
            ("We Will Rock You", 3, "Rock", 0.99, 122000),
        ],
    )
    conn.executemany(
        "INSERT INTO customers(first_name, last_name, country, city, email) VALUES(?,?,?,?,?)",
        [
            ("Alice", "Smith", "USA", "New York", "alice@x.com"),
            ("Bob", "Jones", "Canada", "Toronto", "bob@x.com"),
            ("Cara", "Lee", "Brazil", "Sao Paulo", "cara@x.com"),
        ],
    )
    conn.executemany("INSERT INTO invoices(customer_id, invoice_date, total) VALUES(?,?,?)", [
        (1, "2024-01-15", 15.98), (2, "2024-02-01", 1.29), (1, "2024-03-10", 2.58),
    ])
    conn.executemany(
        "INSERT INTO invoice_lines(invoice_id, track_id, unit_price, quantity) VALUES(?,?,?,?)",
        [(1, 1, 0.99, 2), (2, 2, 1.29, 1), (3, 4, 0.99, 2)],
    )
    conn.executemany(
        "INSERT INTO employees(first_name, last_name, title, city) VALUES(?,?,?,?)",
        [("Jane", "Doe", "Sales Manager", "Calgary"), ("John", "Smith", "IT Staff", "Edmonton")],
    )
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
