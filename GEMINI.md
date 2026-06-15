# Project Overview: NQL (Natural Query Language)

This document provides essential context for agents and developers working on the `NQL` project.

## Core Mission
`NQL` is a lightweight, offline-first Python framework that converts natural language into safe, deterministic SQL queries. It is specifically designed to power multi-tenant ERP chatbots using **less than 300MB of RAM**.

**"Ask questions in plain English. Get safe SQL and results."**

## NQL v2.0 Release Candidate 1 (RC1)

This milestone addresses critical production gaps for SaaS and Enterprise deployments.

### RC1 Key Achievements
1.  **🛡️ Tenant-Safe Schema Resolution:** The API no longer accepts raw schema names. `ERPBot.ask()` uses a configurable `schema_resolver` to map `tenant_id` to isolated database schemas.
2.  **🧠 Semantic Column Resolver:** Intelligent ranking prevents incorrect column selection (e.g., correctly picking `students.name` over `students.father_name` when "names" is requested).
3.  **🔗 Semantic Join Intelligence:** Path discovery now uses Dijkstra's with semantic weights, prioritizing relationships that align with query tokens.
4.  **❓ Ambiguity Clarification:** When multiple concepts match equally well, NQL returns a structured `clarification` object to the frontend rather than guessing.
5.  **📊 Multi-Factor Confidence:** API responses now include a `confidence_details` breakdown (Matcher, Planner, Join) for full transparency.
6.  **🔄 Versioned Caching:** The metadata cache now includes `model_version` and `plugin_version` to prevent stale fingerprints.

## System Architecture

### 1. Backend Components (`nql/`)
- **Engine (`engine.py`):** Exposes `ERPBot`. Orchestrates tenant-safe flows and multi-turn merging.
- **Planner (`ml_planner.py`):** Features the **Semantic Column Resolver** and **Projection Engine**.
- **Graph (`graph.py`):** Dijkstra-based **Semantic Join Discovery**.
- **Matcher (`matcher.py`):** N-Gram matching with **Projection Concept detection**.
- **Memory (`enterprise/memory.py`):** Context-aware SessionManager for ERP drill-downs.

## Roadmap to Stable v2.0

1.  **Large Scale Benchmarking:** Execute `benchmarks/large_scale_gen.py` and validate against 1000+ queries.
2.  **Multi-Database Certification:** Confirm parity across PostgreSQL, MySQL, and SQL Server.
3.  **Plugin Expansion:** Add 1000+ synonyms to the official ERP packs.

## Conventions
- **Safety First:** Never trust user input for schema names. Always use the `resolver`.
- **Deterministic Logic:** Prefer the rule-based Column Resolver over ML guessing for sensitive projections.
- **Resource Discipline:** Keep MiniLM quantized and RAM < 300MB.
