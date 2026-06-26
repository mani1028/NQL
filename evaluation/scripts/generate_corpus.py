"""Generate labeled query corpora from schema specifications.

Run from repo root::

    python -m evaluation.scripts.generate_corpus
    python -m evaluation.scripts.generate_corpus --schema northwind
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "datasets"

# Per-schema query templates. Each entry becomes one labeled query.
SCHEMA_SPECS: Dict[str, List[Dict[str, Any]]] = {
    "chinook": [
        {"question": "show artists", "category": "entity", "tags": ["list"], "expect_contains": ["from artists"]},
        {"question": "list all albums", "category": "entity", "tags": ["list"], "expect_contains": ["from albums"]},
        {"question": "show tracks", "category": "entity", "tags": ["list"], "expect_contains": ["from tracks"]},
        {"question": "show customers", "category": "entity", "tags": ["list"], "expect_contains": ["from customers"]},
        {"question": "show employees", "category": "entity", "tags": ["list"], "expect_contains": ["from employees"]},
        {"question": "show invoices", "category": "entity", "tags": ["list"], "expect_contains": ["from invoices"]},
        {"question": "count artists", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "artists"]},
        {"question": "how many customers", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "customers"]},
        {"question": "count tracks", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "tracks"]},
        {"question": "count albums", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "albums"]},
        {"question": "count invoices", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "invoices"]},
        {"question": "show customer names", "category": "projection", "tags": ["projection"], "expect_contains": ["customers", "first_name"]},
        {"question": "show track names", "category": "projection", "tags": ["projection"], "expect_contains": ["tracks", "name"]},
        {"question": "show album titles", "category": "projection", "tags": ["projection"], "expect_contains": ["albums", "title"]},
        {"question": "show artist names", "category": "projection", "tags": ["projection"], "expect_contains": ["artists", "name"]},
        {"question": "customers in USA", "category": "filter", "tags": ["filter"], "expect_contains": ["customers", "usa"]},
        {"question": "customers in Canada", "category": "filter", "tags": ["filter"], "expect_contains": ["customers", "canada"]},
        {"question": "customers in Brazil", "category": "filter", "tags": ["filter"], "expect_contains": ["customers", "brazil"]},
        {"question": "tracks over 1", "category": "filter", "tags": ["filter", "numeric"], "expect_contains": ["tracks", ">"]},
        {"question": "rock tracks", "category": "filter", "tags": ["filter"], "expect_contains": ["tracks", "rock"]},
        {"question": "metal tracks", "category": "filter", "tags": ["filter"], "expect_contains": ["tracks", "metal"]},
        {"question": "employees in Calgary", "category": "filter", "tags": ["filter"], "expect_contains": ["employees", "calgary"]},
        {"question": "employees in Edmonton", "category": "filter", "tags": ["filter"], "expect_contains": ["employees", "edmonton"]},
        {"question": "top 5 tracks", "category": "limit", "tags": ["limit", "sort"], "expect_contains": ["tracks", "limit 5"]},
        {"question": "top 3 customers", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 3", "customers"]},
        {"question": "show invoices with customers", "category": "join", "tags": ["join"], "expect_contains": ["join", "invoices", "customers"]},
        {"question": "show albums with artists", "category": "join", "tags": ["join"], "expect_contains": ["join", "albums", "artists"]},
        {"question": "tracks with albums", "category": "join", "tags": ["join"], "expect_contains": ["join", "tracks", "albums"]},
        {"question": "average invoice total", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "invoices"]},
        {"question": "total invoice amount", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "invoices"]},
        {"question": "average track price", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "tracks"]},
        {"question": "highest track price", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "lowest track price", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "asc"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
        {"question": "tell me a joke", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "school": [
        {"question": "show schools", "category": "entity", "tags": ["list"], "expect_contains": ["from schools"]},
        {"question": "show students", "category": "entity", "tags": ["list"], "expect_contains": ["from students"]},
        {"question": "show directors", "category": "entity", "tags": ["list"], "expect_contains": ["from directors"]},
        {"question": "show fees", "category": "entity", "tags": ["list"], "expect_contains": ["from fees"]},
        {"question": "show school names", "category": "projection", "tags": ["projection"], "expect_contains": ["schools.name"]},
        {"question": "director names", "category": "projection", "tags": ["projection"], "expect_contains": ["directors.name"]},
        {"question": "show student emails", "category": "projection", "tags": ["projection"], "expect_contains": ["email", "students"]},
        {"question": "show father names of students", "category": "projection", "tags": ["projection"], "expect_contains": ["father_name"]},
        {"question": "show directors with schools", "category": "join", "tags": ["join"], "expect_contains": ["join", "directors", "schools"]},
        {"question": "schools in hyderabad", "category": "filter", "tags": ["filter"], "expect_contains": ["hyderabad"]},
        {"question": "schools in mumbai", "category": "filter", "tags": ["filter"], "expect_contains": ["mumbai"]},
        {"question": "schools in pune", "category": "filter", "tags": ["filter"], "expect_contains": ["pune"]},
        {"question": "schools opened after 2022", "category": "filter", "tags": ["filter", "numeric"], "expect_contains": ["2022", ">"]},
        {"question": "schools opened before 2020", "category": "filter", "tags": ["filter", "numeric"], "expect_contains": ["2020", "<"]},
        {"question": "active schools", "category": "filter", "tags": ["filter"], "expect_contains": ["active", "schools"]},
        {"question": "show female students", "category": "filter", "tags": ["filter"], "expect_contains": ["female", "students"]},
        {"question": "show male students", "category": "filter", "tags": ["filter"], "expect_contains": ["male", "students"]},
        {"question": "students with marks over 80", "category": "filter", "tags": ["filter", "numeric"], "expect_contains": [">", "students"]},
        {"question": "students without attendance", "category": "antijoin", "tags": ["antijoin"], "expect_contains": ["students", "not exists"]},
        {"question": "students with pending fees", "category": "join", "tags": ["join", "filter"], "expect_contains": ["join", "students", "fees"]},
        {"question": "top 10 schools", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 10", "schools"]},
        {"question": "top 5 students", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 5", "students"]},
        {"question": "count schools", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "schools"]},
        {"question": "count students", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "students"]},
        {"question": "count directors", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "directors"]},
        {"question": "average fees", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "fees"]},
        {"question": "mean marks", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "marks"]},
        {"question": "sum fees", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "fees"]},
        {"question": "highest marks", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "lowest marks", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "asc"]},
        {"question": "newest schools", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "oldest schools", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "asc"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "ecommerce": [
        {"question": "show customers", "category": "entity", "tags": ["list"], "expect_contains": ["from customers"]},
        {"question": "show orders", "category": "entity", "tags": ["list"], "expect_contains": ["from orders"]},
        {"question": "show products", "category": "entity", "tags": ["list"], "expect_contains": ["from products"]},
        {"question": "count orders", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "orders"]},
        {"question": "count customers", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "customers"]},
        {"question": "count products", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "products"]},
        {"question": "products over 100", "category": "filter", "tags": ["filter", "numeric"], "expect_contains": [">", "products"]},
        {"question": "customers in USA", "category": "filter", "tags": ["filter"], "expect_contains": ["usa", "customers"]},
        {"question": "active customers", "category": "filter", "tags": ["filter"], "expect_contains": ["active", "customers"]},
        {"question": "pending orders", "category": "filter", "tags": ["filter"], "expect_contains": ["pending", "orders"]},
        {"question": "show product titles", "category": "projection", "tags": ["projection"], "expect_contains": ["title", "products"]},
        {"question": "show furniture products", "category": "filter", "tags": ["filter"], "expect_contains": ["furniture", "products"]},
        {"question": "orders with customers", "category": "join", "tags": ["join"], "expect_contains": ["join", "orders", "customers"]},
        {"question": "average order total", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "orders"]},
        {"question": "total revenue", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum("]},
        {"question": "top 5 products", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 5", "products"]},
        {"question": "largest order", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "latest orders", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "tell me a joke", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "crm": [
        {"question": "show companies", "category": "entity", "tags": ["list"], "expect_contains": ["from companies"]},
        {"question": "show contacts", "category": "entity", "tags": ["list"], "expect_contains": ["from contacts"]},
        {"question": "show deals", "category": "entity", "tags": ["list"], "expect_contains": ["from deals"]},
        {"question": "show activities", "category": "entity", "tags": ["list"], "expect_contains": ["from activities"]},
        {"question": "count contacts", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "contacts"]},
        {"question": "count deals", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "deals"]},
        {"question": "active contacts", "category": "filter", "tags": ["filter"], "expect_contains": ["active", "contacts"]},
        {"question": "contacts in acme", "category": "filter", "tags": ["filter"], "expect_contains": ["contacts"]},
        {"question": "closed deals", "category": "filter", "tags": ["filter"], "expect_contains": ["closed", "deals"]},
        {"question": "show contact names", "category": "projection", "tags": ["projection"], "expect_contains": ["contacts", "name"]},
        {"question": "deals with contacts", "category": "join", "tags": ["join"], "expect_contains": ["join", "deals", "contacts"]},
        {"question": "total deal amount", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "deals"]},
        {"question": "average deal amount", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "deals"]},
        {"question": "highest deal amount", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "top 5 deals", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 5", "deals"]},
        {"question": "who won the world cup", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "hospital": [
        {"question": "show patients", "category": "entity", "tags": ["list"], "expect_contains": ["from patients"]},
        {"question": "show doctors", "category": "entity", "tags": ["list"], "expect_contains": ["from doctors"]},
        {"question": "show appointments", "category": "entity", "tags": ["list"], "expect_contains": ["from appointments"]},
        {"question": "show prescriptions", "category": "entity", "tags": ["list"], "expect_contains": ["from prescriptions"]},
        {"question": "count patients", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "patients"]},
        {"question": "how many patients", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "patients"]},
        {"question": "count doctors", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "doctors"]},
        {"question": "female patients", "category": "filter", "tags": ["filter"], "expect_contains": ["female", "patients"]},
        {"question": "male patients", "category": "filter", "tags": ["filter"], "expect_contains": ["male", "patients"]},
        {"question": "scheduled appointments", "category": "filter", "tags": ["filter"], "expect_contains": ["scheduled", "appointments"]},
        {"question": "cardiology doctors", "category": "filter", "tags": ["filter"], "expect_contains": ["cardiology", "doctors"]},
        {"question": "show patient names", "category": "projection", "tags": ["projection"], "expect_contains": ["patients", "name"]},
        {"question": "appointments with patients", "category": "join", "tags": ["join"], "expect_contains": ["join", "appointments", "patients"]},
        {"question": "average patient age", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "patients"]},
        {"question": "oldest patients", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "asc"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "northwind": [
        {"question": "show products", "category": "entity", "tags": ["list"], "expect_contains": ["from products"]},
        {"question": "show customers", "category": "entity", "tags": ["list"], "expect_contains": ["from customers"]},
        {"question": "show orders", "category": "entity", "tags": ["list"], "expect_contains": ["from orders"]},
        {"question": "show employees", "category": "entity", "tags": ["list"], "expect_contains": ["from employees"]},
        {"question": "show categories", "category": "entity", "tags": ["list"], "expect_contains": ["from categories"]},
        {"question": "show suppliers", "category": "entity", "tags": ["list"], "expect_contains": ["from suppliers"]},
        {"question": "count products", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "products"]},
        {"question": "count orders", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "orders"]},
        {"question": "count customers", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "customers"]},
        {"question": "products over 15", "category": "filter", "tags": ["filter", "numeric"], "expect_contains": [">", "products"]},
        {"question": "customers in Germany", "category": "filter", "tags": ["filter"], "expect_contains": ["germany", "customers"]},
        {"question": "customers in Canada", "category": "filter", "tags": ["filter"], "expect_contains": ["canada", "customers"]},
        {"question": "active customers", "category": "filter", "tags": ["filter"], "expect_contains": ["active", "customers"]},
        {"question": "pending orders", "category": "filter", "tags": ["filter"], "expect_contains": ["pending", "orders"]},
        {"question": "shipped orders", "category": "filter", "tags": ["filter"], "expect_contains": ["shipped", "orders"]},
        {"question": "show product names", "category": "projection", "tags": ["projection"], "expect_contains": ["products", "name"]},
        {"question": "orders with customers", "category": "join", "tags": ["join"], "expect_contains": ["join", "orders", "customers"]},
        {"question": "products with categories", "category": "join", "tags": ["join"], "expect_contains": ["join", "products", "categories"]},
        {"question": "order details with products", "category": "join", "tags": ["join"], "expect_contains": ["join", "order_details", "products"]},
        {"question": "average product price", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "products"]},
        {"question": "total freight", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "freight"]},
        {"question": "highest product price", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "top 5 products", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 5", "products"]},
        {"question": "newest orders", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "sakila": [
        {"question": "show films", "category": "entity", "tags": ["list"], "expect_contains": ["from films"]},
        {"question": "show customers", "category": "entity", "tags": ["list"], "expect_contains": ["from customers"]},
        {"question": "show actors", "category": "entity", "tags": ["list"], "expect_contains": ["from actors"]},
        {"question": "show rentals", "category": "entity", "tags": ["list"], "expect_contains": ["from rentals"]},
        {"question": "show payments", "category": "entity", "tags": ["list"], "expect_contains": ["from payments"]},
        {"question": "count films", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "films"]},
        {"question": "count customers", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "customers"]},
        {"question": "count rentals", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "rentals"]},
        {"question": "customers in London", "category": "filter", "tags": ["filter"], "expect_contains": ["london", "customers"]},
        {"question": "customers in USA", "category": "filter", "tags": ["filter"], "expect_contains": ["usa", "customers"]},
        {"question": "active customers", "category": "filter", "tags": ["filter"], "expect_contains": ["customers"]},
        {"question": "PG films", "category": "filter", "tags": ["filter"], "expect_contains": ["films", "pg"]},
        {"question": "show film titles", "category": "projection", "tags": ["projection"], "expect_contains": ["films", "title"]},
        {"question": "show actor names", "category": "projection", "tags": ["projection"], "expect_contains": ["actors", "first_name"]},
        {"question": "rentals with customers", "category": "join", "tags": ["join"], "expect_contains": ["join", "rentals", "customers"]},
        {"question": "films with categories", "category": "join", "tags": ["join"], "expect_contains": ["join", "films", "categories"]},
        {"question": "average rental rate", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "films"]},
        {"question": "total payment amount", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "payments"]},
        {"question": "highest rental rate", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "latest rentals", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "top 10 films", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 10", "films"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "pagila": [
        {"question": "show films", "category": "entity", "tags": ["list"], "expect_contains": ["from film"]},
        {"question": "show customers", "category": "entity", "tags": ["list"], "expect_contains": ["from customer"]},
        {"question": "show actors", "category": "entity", "tags": ["list"], "expect_contains": ["from actor"]},
        {"question": "show rentals", "category": "entity", "tags": ["list"], "expect_contains": ["from rental"]},
        {"question": "count films", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "film"]},
        {"question": "count customers", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "customer"]},
        {"question": "customers in USA", "category": "filter", "tags": ["filter"], "expect_contains": ["usa", "customer"]},
        {"question": "customers in Atlanta", "category": "filter", "tags": ["filter"], "expect_contains": ["atlanta", "customer"]},
        {"question": "PG films", "category": "filter", "tags": ["filter"], "expect_contains": ["film", "pg"]},
        {"question": "show film titles", "category": "projection", "tags": ["projection"], "expect_contains": ["film", "title"]},
        {"question": "rentals with customers", "category": "join", "tags": ["join"], "expect_contains": ["join", "rental", "customer"]},
        {"question": "films with actors", "category": "join", "tags": ["join"], "expect_contains": ["join", "film", "actor"]},
        {"question": "average rental rate", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "film"]},
        {"question": "total payment amount", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "payment"]},
        {"question": "highest rental rate", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "latest rentals", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "top 5 films", "category": "limit", "tags": ["limit"], "expect_contains": ["limit 5", "film"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "accounting": [
        {"question": "show accounts", "category": "entity", "tags": ["list"], "expect_contains": ["from accounts"]},
        {"question": "show transactions", "category": "entity", "tags": ["list"], "expect_contains": ["from transactions"]},
        {"question": "show invoices", "category": "entity", "tags": ["list"], "expect_contains": ["from invoices"]},
        {"question": "show vendors", "category": "entity", "tags": ["list"], "expect_contains": ["from vendors"]},
        {"question": "show payments", "category": "entity", "tags": ["list"], "expect_contains": ["from payments"]},
        {"question": "count accounts", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "accounts"]},
        {"question": "count transactions", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "transactions"]},
        {"question": "active accounts", "category": "filter", "tags": ["filter"], "expect_contains": ["active", "accounts"]},
        {"question": "open invoices", "category": "filter", "tags": ["filter"], "expect_contains": ["open", "invoices"]},
        {"question": "posted transactions", "category": "filter", "tags": ["filter"], "expect_contains": ["posted", "transactions"]},
        {"question": "vendors in USA", "category": "filter", "tags": ["filter"], "expect_contains": ["usa", "vendors"]},
        {"question": "invoices with accounts", "category": "join", "tags": ["join"], "expect_contains": ["join", "invoices", "accounts"]},
        {"question": "payments with invoices", "category": "join", "tags": ["join"], "expect_contains": ["join", "payments", "invoices"]},
        {"question": "average account balance", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "accounts"]},
        {"question": "total invoice amount", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "invoices"]},
        {"question": "highest account balance", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "latest transactions", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
    "hrms": [
        {"question": "show employees", "category": "entity", "tags": ["list"], "expect_contains": ["from employees"]},
        {"question": "show departments", "category": "entity", "tags": ["list"], "expect_contains": ["from departments"]},
        {"question": "show projects", "category": "entity", "tags": ["list"], "expect_contains": ["from projects"]},
        {"question": "show payroll", "category": "entity", "tags": ["list"], "expect_contains": ["from payroll"]},
        {"question": "count employees", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "employees"]},
        {"question": "count departments", "category": "aggregate", "tags": ["count"], "expect_contains": ["count(", "departments"]},
        {"question": "active employees", "category": "filter", "tags": ["filter"], "expect_contains": ["active", "employees"]},
        {"question": "female employees", "category": "filter", "tags": ["filter"], "expect_contains": ["female", "employees"]},
        {"question": "employees in engineering", "category": "filter", "tags": ["filter"], "expect_contains": ["employees"]},
        {"question": "show employee names", "category": "projection", "tags": ["projection"], "expect_contains": ["employees", "name"]},
        {"question": "employees with departments", "category": "join", "tags": ["join"], "expect_contains": ["join", "employees", "departments"]},
        {"question": "assignments with projects", "category": "join", "tags": ["join"], "expect_contains": ["join", "assignments", "projects"]},
        {"question": "average salary", "category": "aggregate", "tags": ["aggregate", "avg"], "expect_contains": ["avg(", "salary"]},
        {"question": "total payroll amount", "category": "aggregate", "tags": ["aggregate", "sum"], "expect_contains": ["sum(", "payroll"]},
        {"question": "highest salary", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "lowest salary", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "asc"]},
        {"question": "newest employees", "category": "sort", "tags": ["sort"], "expect_contains": ["order by", "desc"]},
        {"question": "what is the weather", "category": "entity", "tags": ["negative"], "expect_error": True},
    ],
}


# Bulk-generated queries to reach Week 1 corpus targets (~100+ per schema).
BULK_CONFIG: Dict[str, Dict[str, Any]] = {
    "chinook": {
        "entities": ["artists", "albums", "tracks", "customers", "invoices", "employees"],
        "joins": [("invoices", "customers"), ("albums", "artists"), ("tracks", "albums")],
        "filters": [
            ("customers in USA", ["usa"]), ("customers in Canada", ["canada"]),
            ("customers in Brazil", ["brazil"]), ("rock tracks", ["rock"]),
            ("metal tracks", ["metal"]), ("employees in Calgary", ["calgary"]),
        ],
        "aggregates": [
            ("average invoice total", ["avg(", "invoices"]), ("total invoice amount", ["sum(", "invoices"]),
            ("average track price", ["avg(", "tracks"]), ("count artists", ["count(", "artists"]),
        ],
        "sorts": [("highest track price", ["desc"]), ("lowest track price", ["asc"])],
        "limits": [("top 5 tracks", 5), ("top 3 customers", 3), ("top 10 albums", 10)],
    },
    "school": {
        "entities": ["schools", "students", "directors", "fees", "attendance"],
        "joins": [("directors", "schools"), ("students", "schools"), ("fees", "students")],
        "filters": [
            ("schools in hyderabad", ["hyderabad"]), ("schools in mumbai", ["mumbai"]),
            ("active schools", ["active"]), ("female students", ["female"]),
            ("students with marks over 80", [">"]),
        ],
        "aggregates": [
            ("average fees", ["avg(", "fees"]), ("mean marks", ["avg(", "marks"]),
            ("sum fees", ["sum(", "fees"]), ("count schools", ["count(", "schools"]),
        ],
        "sorts": [("highest marks", ["desc"]), ("lowest marks", ["asc"]), ("newest schools", ["desc"])],
        "limits": [("top 10 schools", 10), ("top 5 students", 5)],
    },
    "northwind": {
        "entities": ["products", "customers", "orders", "employees", "categories", "suppliers", "shippers", "order_details"],
        "joins": [("orders", "customers"), ("products", "categories"), ("order_details", "products")],
        "filters": [
            ("customers in Germany", ["germany"]), ("customers in Canada", ["canada"]),
            ("active customers", ["active"]), ("pending orders", ["pending"]),
            ("shipped orders", ["shipped"]), ("products over 15", [">"]),
        ],
        "aggregates": [
            ("average product price", ["avg(", "products"]), ("total freight", ["sum("]),
            ("count products", ["count(", "products"]), ("count orders", ["count(", "orders"]),
        ],
        "sorts": [("highest product price", ["desc"]), ("newest orders", ["desc"])],
        "limits": [("top 5 products", 5), ("top 10 orders", 10)],
    },
    "sakila": {
        "entities": ["films", "customers", "actors", "rentals", "payments", "staff", "inventory"],
        "joins": [("rentals", "customers"), ("films", "categories"), ("payments", "customers")],
        "filters": [
            ("customers in London", ["london"]), ("customers in USA", ["usa"]),
            ("PG films", ["pg"]), ("G films", ["g"]),
        ],
        "aggregates": [
            ("average rental rate", ["avg(", "films"]), ("total payment amount", ["sum(", "payments"]),
            ("count films", ["count(", "films"]), ("count rentals", ["count(", "rentals"]),
        ],
        "sorts": [("highest rental rate", ["desc"]), ("latest rentals", ["desc"])],
        "limits": [("top 10 films", 10), ("top 5 customers", 5)],
    },
    "pagila": {
        "entities": ["films", "customers", "actors", "rentals", "payments"],
        "joins": [("rentals", "customers"), ("films", "actors")],
        "filters": [
            ("customers in USA", ["usa"]), ("customers in Atlanta", ["atlanta"]), ("PG films", ["pg"]),
        ],
        "aggregates": [
            ("average rental rate", ["avg(", "film"]), ("total payment amount", ["sum(", "payment"]),
            ("count films", ["count(", "film"]),
        ],
        "sorts": [("highest rental rate", ["desc"]), ("latest rentals", ["desc"])],
        "limits": [("top 5 films", 5), ("top 10 rentals", 10)],
    },
    "ecommerce": {
        "entities": ["customers", "orders", "products"],
        "joins": [("orders", "customers")],
        "filters": [
            ("customers in USA", ["usa"]), ("active customers", ["active"]),
            ("pending orders", ["pending"]), ("products over 100", [">"]),
        ],
        "aggregates": [
            ("average order total", ["avg(", "orders"]), ("total revenue", ["sum("]),
            ("count orders", ["count(", "orders"]),
        ],
        "sorts": [("largest order", ["desc"]), ("latest orders", ["desc"])],
        "limits": [("top 5 products", 5), ("top 10 orders", 10)],
    },
    "crm": {
        "entities": ["companies", "contacts", "deals", "activities"],
        "joins": [("deals", "contacts"), ("activities", "contacts")],
        "filters": [
            ("active contacts", ["active"]), ("closed deals", ["closed"]),
        ],
        "aggregates": [
            ("total deal amount", ["sum(", "deals"]), ("average deal amount", ["avg(", "deals"]),
            ("count contacts", ["count(", "contacts"]),
        ],
        "sorts": [("highest deal amount", ["desc"])],
        "limits": [("top 5 deals", 5)],
    },
    "hospital": {
        "entities": ["patients", "doctors", "appointments", "prescriptions"],
        "joins": [("appointments", "patients"), ("prescriptions", "patients")],
        "filters": [
            ("female patients", ["female"]), ("male patients", ["male"]),
            ("scheduled appointments", ["scheduled"]), ("cardiology doctors", ["cardiology"]),
        ],
        "aggregates": [
            ("average patient age", ["avg(", "patients"]), ("count patients", ["count(", "patients"]),
        ],
        "sorts": [("oldest patients", ["asc"])],
        "limits": [("top 5 patients", 5)],
    },
    "accounting": {
        "entities": ["accounts", "transactions", "invoices", "vendors", "payments", "budgets"],
        "joins": [("invoices", "accounts"), ("payments", "invoices")],
        "filters": [
            ("active accounts", ["active"]), ("open invoices", ["open"]),
            ("posted transactions", ["posted"]), ("vendors in USA", ["usa"]),
        ],
        "aggregates": [
            ("average account balance", ["avg(", "accounts"]), ("total invoice amount", ["sum(", "invoices"]),
            ("count accounts", ["count(", "accounts"]),
        ],
        "sorts": [("highest account balance", ["desc"]), ("latest transactions", ["desc"])],
        "limits": [("top 5 invoices", 5)],
    },
    "hrms": {
        "entities": ["employees", "departments", "projects", "assignments", "payroll", "leave_requests"],
        "joins": [("employees", "departments"), ("assignments", "projects")],
        "filters": [
            ("active employees", ["active"]), ("female employees", ["female"]),
        ],
        "aggregates": [
            ("average salary", ["avg(", "salary"]), ("total payroll amount", ["sum(", "payroll"]),
            ("count employees", ["count(", "employees"]),
        ],
        "sorts": [("highest salary", ["desc"]), ("lowest salary", ["asc"]), ("newest employees", ["desc"])],
        "limits": [("top 10 employees", 10)],
    },
}

_VERBS = ["show", "list", "display", "find", "get", "fetch"]


def _bulk_queries(schema: str) -> List[Dict[str, Any]]:
    cfg = BULK_CONFIG.get(schema, {})
    out: List[Dict[str, Any]] = []
    seen = set()

    def add(q: Dict[str, Any]) -> None:
        key = q["question"]
        if key not in seen:
            seen.add(key)
            out.append(q)

    for entity in cfg.get("entities", []):
        table = entity.rstrip("s") if entity.endswith("s") else entity
        for verb in _VERBS:
            add({"question": f"{verb} {entity}", "category": "entity", "tags": ["list"],
                 "expect_contains": [f"from {table}"]})
        add({"question": f"count {entity}", "category": "aggregate", "tags": ["count"],
             "expect_contains": ["count(", table]})
        add({"question": f"how many {entity}", "category": "aggregate", "tags": ["count"],
             "expect_contains": ["count(", table]})

    for left, right in cfg.get("joins", []):
        lt, rt = left.rstrip("s"), right.rstrip("s")
        add({"question": f"{left} with {right}", "category": "join", "tags": ["join"],
             "expect_contains": ["join", lt, rt]})
        add({"question": f"show {left} with {right}", "category": "join", "tags": ["join"],
             "expect_contains": ["join", lt, rt]})

    for question, frags in cfg.get("filters", []):
        add({"question": question, "category": "filter", "tags": ["filter"],
             "expect_contains": frags})

    for question, frags in cfg.get("aggregates", []):
        add({"question": question, "category": "aggregate", "tags": ["aggregate"],
             "expect_contains": frags})

    for question, dirs in cfg.get("sorts", []):
        add({"question": question, "category": "sort", "tags": ["sort"],
             "expect_contains": ["order by", dirs[0]]})

    for question, n in cfg.get("limits", []):
        add({"question": question, "category": "limit", "tags": ["limit"],
             "expect_contains": [f"limit {n}"]})

    for entity in cfg.get("entities", []):
        table = entity.rstrip("s") if entity.endswith("s") else entity
        for n in (1, 2, 3, 4, 6, 8, 15, 20, 25):
            add({"question": f"top {n} {entity}", "category": "limit", "tags": ["limit"],
                 "expect_contains": [f"limit {n}", table]})

    return out


def _expand_variants(specs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Duplicate core templates with phrasing variants to reach corpus targets."""
    out = list(specs)
    variants = []
    for q in specs:
        if q.get("expect_error"):
            continue
        base = q["question"]
        cat = q.get("category", "entity")
        if cat == "entity" and base.startswith("show "):
            entity = base[5:]
            variants.append({**q, "question": f"list all {entity}"})
            variants.append({**q, "question": f"get {entity}"})
        if cat == "aggregate" and "count" in q.get("tags", []):
            entity = base.replace("count ", "").replace("how many ", "")
            variants.append({**q, "question": f"how many {entity}"})
        if cat == "filter" and " in " in base:
            variants.append({**q, "question": base.replace(" in ", " from ")})
    return out + variants


def generate(schema: str, expand: bool = True) -> List[Dict[str, Any]]:
    specs = list(SCHEMA_SPECS.get(schema, []))
    specs.extend(_bulk_queries(schema))
    if expand:
        specs = _expand_variants(specs)
    # Deduplicate by question text
    seen, unique = set(), []
    for q in specs:
        if q["question"] not in seen:
            seen.add(q["question"])
            unique.append(q)
    return unique


def write_corpus(schema: str, expand: bool = True) -> Path:
    queries = generate(schema, expand=expand)
    out = DATASETS / schema / "queries.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(queries, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate evaluation query corpora")
    parser.add_argument("--schema", action="append", dest="schemas", help="Schema name (default: all)")
    parser.add_argument("--no-expand", action="store_true", help="Skip phrasing variants")
    args = parser.parse_args()
    names = args.schemas or sorted(SCHEMA_SPECS.keys())
    total = 0
    for name in names:
        path = write_corpus(name, expand=not args.no_expand)
        count = len(json.loads(path.read_text()))
        total += count
        print(f"  {name:12} {count:4} queries -> {path}")
    print(f"Total: {total} queries across {len(names)} schemas")


if __name__ == "__main__":
    main()
