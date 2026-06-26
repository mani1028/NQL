"""Northwind-style schema (subset, offline)."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT, description TEXT);
        CREATE TABLE suppliers (id INTEGER PRIMARY KEY, name TEXT, city TEXT, country TEXT);
        CREATE TABLE products (
            id INTEGER PRIMARY KEY, name TEXT, unit_price REAL, units_in_stock INTEGER,
            category_id INTEGER REFERENCES categories(id), supplier_id INTEGER REFERENCES suppliers(id),
            discontinued INTEGER DEFAULT 0
        );
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, city TEXT, country TEXT, status TEXT);
        CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, title TEXT, city TEXT, hired_date TEXT);
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
            employee_id INTEGER REFERENCES employees(id), order_date TEXT, shipped_date TEXT,
            freight REAL, status TEXT
        );
        CREATE TABLE order_details (
            id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id),
            product_id INTEGER REFERENCES products(id), unit_price REAL, quantity INTEGER
        );
        CREATE TABLE shippers (id INTEGER PRIMARY KEY, name TEXT, phone TEXT);
        """
    )
    conn.executemany("INSERT INTO categories(name,description) VALUES(?,?)", [
        ("Beverages", "Drinks"), ("Condiments", "Sauces"), ("Confections", "Sweets"),
    ])
    conn.executemany("INSERT INTO suppliers(name,city,country) VALUES(?,?,?)", [
        ("Exotic Liquids", "London", "UK"), ("Tokyo Traders", "Tokyo", "Japan"),
    ])
    conn.executemany(
        "INSERT INTO products(name,unit_price,units_in_stock,category_id,supplier_id) VALUES(?,?,?,?,?)",
        [
            ("Chai", 18.0, 39, 1, 1), ("Anise Syrup", 10.0, 13, 2, 1),
            ("Chef Anton Cajun", 22.0, 53, 2, 2), ("Chocolate", 9.5, 25, 3, 2),
        ],
    )
    conn.executemany("INSERT INTO customers(name,city,country,status) VALUES(?,?,?,?)", [
        ("Alfreds", "Berlin", "Germany", "Active"), ("Around Town", "Toronto", "Canada", "Active"),
        ("Bottom-Dollar", "Mexico", "Mexico", "Inactive"),
    ])
    conn.executemany("INSERT INTO employees(name,title,city,hired_date) VALUES(?,?,?,?)", [
        ("Nancy", "Sales Rep", "Seattle", "2020-01-15"), ("Andrew", "VP Sales", "London", "2018-06-01"),
    ])
    conn.executemany(
        "INSERT INTO orders(customer_id,employee_id,order_date,shipped_date,freight,status) VALUES(?,?,?,?,?,?)",
        [
            (1, 1, "2024-01-10", "2024-01-12", 12.5, "Shipped"),
            (2, 2, "2024-02-05", "2024-02-08", 8.0, "Pending"),
            (1, 1, "2024-03-01", None, 15.0, "Pending"),
        ],
    )
    conn.executemany(
        "INSERT INTO order_details(order_id,product_id,unit_price,quantity) VALUES(?,?,?,?)",
        [(1, 1, 18.0, 10), (1, 2, 10.0, 5), (2, 3, 22.0, 3)],
    )
    conn.executemany("INSERT INTO shippers(name,phone) VALUES(?,?)", [
        ("Speedy Express", "555-0100"), ("United Package", "555-0200"),
    ])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
