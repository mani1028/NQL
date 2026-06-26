"""Pagila-style schema (PostgreSQL Pagila subset, SQLite offline)."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE film (id INTEGER PRIMARY KEY, title TEXT, release_year INTEGER,
            rental_rate REAL, length INTEGER, rating TEXT);
        CREATE TABLE actor (id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT);
        CREATE TABLE film_actor (film_id INTEGER REFERENCES film(id), actor_id INTEGER REFERENCES actor(id));
        CREATE TABLE customer (id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT,
            email TEXT, city TEXT, country TEXT, active INTEGER);
        CREATE TABLE rental (id INTEGER PRIMARY KEY, rental_date TEXT, return_date TEXT,
            film_id INTEGER REFERENCES film(id), customer_id INTEGER REFERENCES customer(id),
            staff_id INTEGER);
        CREATE TABLE payment (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customer(id),
            amount REAL, payment_date TEXT);
        CREATE TABLE category (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE film_category (film_id INTEGER REFERENCES film(id), category_id INTEGER REFERENCES category(id));
        """
    )
    conn.executemany("INSERT INTO film(title,release_year,rental_rate,length,rating) VALUES(?,?,?,?,?)", [
        ("Amadeus Holy", 2006, 0.99, 113, "PG"), ("Bananas Zion", 2006, 2.99, 88, "G"),
        ("Cairo Conspiracy", 2006, 4.99, 95, "PG-13"),
    ])
    conn.executemany("INSERT INTO actor(first_name,last_name) VALUES(?,?)", [
        ("Bob", "Fawcett"), ("Cary", "McQueen"), ("Danny", "Glover"),
    ])
    conn.executemany("INSERT INTO film_actor(film_id,actor_id) VALUES(?,?)", [(1, 1), (2, 2), (3, 3)])
    conn.executemany(
        "INSERT INTO customer(first_name,last_name,email,city,country,active) VALUES(?,?,?,?,?,?)",
        [("Anna", "Hill", "anna@x.com", "Atlanta", "USA", 1),
         ("Eleanor", "Hunt", "eleanor@x.com", "Dallas", "USA", 1)],
    )
    conn.executemany(
        "INSERT INTO rental(rental_date,return_date,film_id,customer_id,staff_id) VALUES(?,?,?,?,?)",
        [("2024-01-01", "2024-01-05", 1, 1, 1), ("2024-02-10", None, 2, 2, 1)],
    )
    conn.executemany("INSERT INTO payment(customer_id,amount,payment_date) VALUES(?,?,?)", [
        (1, 0.99, "2024-01-01"), (2, 4.99, "2024-02-10"),
    ])
    conn.executemany("INSERT INTO category(name) VALUES(?)", [("Classics",), ("Family",), ("Sports",)])
    conn.executemany("INSERT INTO film_category(film_id,category_id) VALUES(?,?)", [(1, 1), (2, 2), (3, 3)])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
