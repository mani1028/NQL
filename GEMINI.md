# Project Overview: NQL (Natural Query Language)

This document provides essential context for agents and developers working on the `NQL` project.

## Core Mission
`NQL` is an offline-first, lightweight, plug-and-play Python framework that converts
natural language into safe, deterministic SQL queries for any SQL database.

**"Ask questions in plain English. Get safe SQL and results."**

Design constraints: fully offline by default, no model downloads, core RAM in the
tens of MB, deterministic SQL, SELECT-only safety, no hardcoded synonyms.

## NQL v3.0 — Offline-First, Lightweight, Plug-and-Play

### Key principles
1. **Model is an extension, not a dependency.** The core (`pip install nql`)
   depends only on SQLAlchemy, RapidFuzz and Pydantic. Heavier semantic backends
   (torch/onnx/static embeddings) and the LLM re-ranker are optional extras and
   must never be imported at runtime unless explicitly selected.
2. **Offline by default.** The default `lexical` backend needs no network. `auto`
   selection always degrades gracefully to lexical.
3. **Deterministic & safe.** SQL is always assembled by the rule-based builder
   and validated as SELECT-only. The optional LLM backend only re-ranks schema
   candidates; it never generates SQL.
4. **No hardcoded domain vocabulary.** Filters come from profiled data values;
   domain synonyms are opt-in via plugins.
5. **Honest confidence.** Confidence reflects token coverage, not just match
   scores. Ambiguity → clarification, not guessing.

## System Architecture

### Public API
- **`NQL` (`api.py`):** plug-and-play facade. Auto-backend, convenience
  formatters (`table`/`json`/`csv`/`markdown`), chat commands. `ERPBot` is a
  backward-compatible alias.

### Backend components (`nql/`)
- **Engine (`engine.py`):** orchestration, multi-turn memory wiring, confidence,
  targeted ambiguity detection, tenant-safe schema resolution.
- **Semantic (`semantic/`):** pluggable backends — `lexical`, `model2vec`,
  `fastembed`, `transformer`, `llm` — behind one interface, chosen by `factory.py`.
- **Matcher (`matcher.py`):** n-gram + fuzzy matching with profiled-value and
  plugin-synonym injection; short-token exact-match guard.
- **Planner (`ml_planner.py`):** primary-entity detection, projection vs filter,
  data-driven value filters, numeric comparison filters, join gating.
- **Graph (`graph.py`):** Dijkstra join discovery with semantic weights.
- **Scanner/Profiler (`scanner.py`, `schema/profiler.py`):** schema introspection
  (keys/indexes/unique) + profiling (row counts, sample values, ranges).
- **Validator (`validator.py`):** SELECT-only gatekeeper.
- **Memory (`enterprise/memory.py`):** generic follow-up rewriter + conservative
  context inheritance (no cross-entity leakage).

## Conventions
- **Safety first:** never trust user input for schema names; use the `resolver`.
- **Lazy heavy imports:** guard every optional dependency; check with `find_spec`,
  import only on use.
- **Determinism:** prefer rule-based resolution; the LLM tier re-ranks only.
- **Resource discipline:** keep the default path free of torch and downloads.

## Testing & benchmarking
- `pytest -q` — 35 offline tests (no network).
- `python benchmark.py` — accuracy/latency/RAM via tracemalloc; `--backend` to
  compare tiers.
