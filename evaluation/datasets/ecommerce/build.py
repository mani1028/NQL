"""E-commerce schema for evaluation."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT, country TEXT, status TEXT);
        CREATE TABLE products (id INTEGER PRIMARY KEY, title TEXT, category TEXT, price REAL, stock INTEGER);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), total REAL, status TEXT);
        CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id),
            product_id INTEGER REFERENCES products(id), quantity INTEGER);
        """
    )
    conn.executemany("INSERT INTO customers(name,email,country,status) VALUES(?,?,?,?)", [
        ("Alice", "a@x.com", "USA", "Active"), ("Bob", "b@x.com", "UK", "Inactive"),
        ("Cara", "c@x.com", "USA", "Active"),
    ])
    conn.executemany("INSERT INTO products(title,category,price,stock) VALUES(?,?,?,?)", [
        ("Laptop", "Electronics", 999.0, 10), ("Mouse", "Electronics", 25.0, 200),
        ("Desk", "Furniture", 150.0, 5),
    ])
    conn.executemany("INSERT INTO orders(customer_id,total,status) VALUES(?,?,?)", [
        (1, 1024.0, "Shipped"), (2, 25.0, "Pending"), (1, 150.0, "Shipped"),
    ])
    conn.executemany("INSERT INTO order_items(order_id,product_id,quantity) VALUES(?,?,?)", [
        (1, 1, 1), (1, 2, 1), (2, 2, 1), (3, 3, 1),
    ])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
