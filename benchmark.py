"""NQL benchmark harness — accuracy, latency and RAM, fully offline.

Usage:
    python benchmark.py                      # built-in e-commerce benchmark
    python benchmark.py --file bench.json    # custom {question, expected_sql} set
    python benchmark.py --backend model2vec  # compare a different backend

No heavy dependencies: RAM is measured with tracemalloc (stdlib).
"""
import argparse
import json
import os
import sqlite3
import statistics
import time
import tracemalloc

from nql import NQL, Config


def build_ecommerce_db(path: str) -> None:
    if os.path.exists(path):
        os.remove(path)
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT,
            country TEXT, status TEXT);
        CREATE TABLE products (id INTEGER PRIMARY KEY, title TEXT, category TEXT,
            price REAL, stock INTEGER);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
            total REAL, status TEXT);
        CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id),
            product_id INTEGER REFERENCES products(id), quantity INTEGER);
        """
    )
    conn.executemany("INSERT INTO customers(name,email,country,status) VALUES(?,?,?,?)",
                     [("Alice", "a@x.com", "USA", "Active"), ("Bob", "b@x.com", "UK", "Inactive"),
                      ("Cara", "c@x.com", "USA", "Active")])
    conn.executemany("INSERT INTO products(title,category,price,stock) VALUES(?,?,?,?)",
                     [("Laptop", "Electronics", 999.0, 10), ("Mouse", "Electronics", 25.0, 200),
                      ("Desk", "Furniture", 150.0, 5)])
    conn.executemany("INSERT INTO orders(customer_id,total,status) VALUES(?,?,?)",
                     [(1, 1024.0, "Shipped"), (2, 25.0, "Pending"), (1, 150.0, "Shipped")])
    conn.executemany("INSERT INTO order_items(order_id,product_id,quantity) VALUES(?,?,?)",
                     [(1, 1, 1), (1, 2, 1), (2, 2, 1), (3, 3, 1)])
    conn.commit()
    conn.close()


BUILTIN_SET = [
    {"question": "show customers", "expect_contains": "from customers"},
    {"question": "count orders", "expect_contains": "count(*)"},
    {"question": "products over 100", "expect_contains": ">"},
    {"question": "customers in USA", "expect_contains": "usa"},
    {"question": "active customers", "expect_contains": "active"},
    {"question": "show product titles", "expect_contains": "title"},
    {"question": "pending orders", "expect_contains": "pending"},
    {"question": "show furniture products", "expect_contains": "furniture"},
]


def run(backend: str, dataset, db_url: str):
    cfg = Config(semantic_backend=backend, enable_cache=False)
    tracemalloc.start()
    bot = NQL(db_url, config=cfg)

    latencies, correct, clar = [], 0, 0
    print(f"\nBackend: {bot.active_backend}")
    print("-" * 78)
    for s in dataset:
        q = s["question"]
        t0 = time.perf_counter()
        r = bot.ask(q)
        latencies.append((time.perf_counter() - t0) * 1000)
        if r.clarification:
            clar += 1
        ok = s.get("expect_contains", "").lower() in (r.sql or "").lower()
        if "expected_sql" in s:
            ok = s["expected_sql"].lower().replace(" ", "") in (r.sql or "").lower().replace(" ", "")
        correct += int(ok)
        print(f"{'OK ' if ok else 'XX '} {q:<40} {r.sql[:60]}")
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    n = len(dataset)
    print("-" * 78)
    print(f"Accuracy:    {correct}/{n} ({100*correct/n:.0f}%)")
    print(f"Clarify:     {clar}/{n}")
    print(f"Latency P50: {statistics.median(latencies):.2f} ms")
    print(f"Latency max: {max(latencies):.2f} ms")
    print(f"Peak Python heap: {peak/1024/1024:.1f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=str)
    parser.add_argument("--backend", type=str, default="auto")
    parser.add_argument("--db", type=str)
    args = parser.parse_args()

    if args.file:
        with open(args.file) as f:
            dataset = json.load(f)
        run(args.backend, dataset, args.db or "sqlite:///bench.db")
    else:
        db = "/tmp/nql_bench_ecommerce.db"
        build_ecommerce_db(db)
        run(args.backend, BUILTIN_SET, f"sqlite:///{db}")
