"""Sakila-style DVD rental schema (subset, offline)."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE actors (id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT);
        CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE films (
            id INTEGER PRIMARY KEY, title TEXT, release_year INTEGER, rental_rate REAL,
            length INTEGER, rating TEXT, category_id INTEGER REFERENCES categories(id)
        );
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, email TEXT,
            city TEXT, country TEXT, active INTEGER DEFAULT 1
        );
        CREATE TABLE staff (id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, store_id INTEGER);
        CREATE TABLE rentals (
            id INTEGER PRIMARY KEY, rental_date TEXT, customer_id INTEGER REFERENCES customers(id),
            film_id INTEGER REFERENCES films(id), staff_id INTEGER REFERENCES staff(id),
            return_date TEXT, amount REAL
        );
        CREATE TABLE payments (
            id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
            rental_id INTEGER REFERENCES rentals(id), amount REAL, payment_date TEXT
        );
        CREATE TABLE inventory (id INTEGER PRIMARY KEY, film_id INTEGER REFERENCES films(id), store_id INTEGER);
        """
    )
    conn.executemany("INSERT INTO actors(first_name,last_name) VALUES(?,?)", [
        ("Penelope", "Guiness"), ("Nick", "Wahlberg"), ("Ed", "Chase"),
    ])
    conn.executemany("INSERT INTO categories(name) VALUES(?)", [
        ("Action",), ("Comedy",), ("Drama",),
    ])
    conn.executemany(
        "INSERT INTO films(title,release_year,rental_rate,length,rating,category_id) VALUES(?,?,?,?,?,?)",
        [
            ("Academy Dinosaur", 2006, 0.99, 86, "PG", 1),
            ("Ace Goldfinger", 2006, 4.99, 48, "G", 2),
            ("Adaptation Holes", 2006, 2.99, 50, "NC-17", 3),
        ],
    )
    conn.executemany(
        "INSERT INTO customers(first_name,last_name,email,city,country,active) VALUES(?,?,?,?,?,?)",
        [
            ("Mary", "Smith", "mary@x.com", "London", "UK", 1),
            ("Patricia", "Johnson", "pat@x.com", "New York", "USA", 1),
            ("Linda", "Williams", "linda@x.com", "Paris", "France", 0),
        ],
    )
    conn.executemany("INSERT INTO staff(first_name,last_name,store_id) VALUES(?,?,?)", [
        ("Mike", "Hillyer", 1), ("Jon", "Stephens", 1),
    ])
    conn.executemany(
        "INSERT INTO rentals(rental_date,customer_id,film_id,staff_id,return_date,amount) VALUES(?,?,?,?,?,?)",
        [
            ("2024-01-05", 1, 1, 1, "2024-01-10", 0.99),
            ("2024-02-01", 2, 2, 1, None, 4.99),
        ],
    )
    conn.executemany(
        "INSERT INTO payments(customer_id,rental_id,amount,payment_date) VALUES(?,?,?,?)",
        [(1, 1, 0.99, "2024-01-05"), (2, 2, 4.99, "2024-02-01")],
    )
    conn.executemany("INSERT INTO inventory(film_id,store_id) VALUES(?,?)", [(1, 1), (2, 1), (3, 1)])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
