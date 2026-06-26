# 📄 NQL Project: AI Technical Report & Context Brief

**Project Name:** NQL (Natural Query Language)  
**Framework Goal:** Deterministic, offline-first, plug-and-play NL-to-SQL for any SQL database.  
**Constraint Profile:** Tiny core RAM (tens of MB), CPU-only, no downloads, no hallucinations.

---

## 0. The Tiered "Brain" (model as extension)

The model is **not** part of the core. A single `EmbeddingBackend` interface
(`nql/semantic/`) backs swappable tiers, chosen by `factory.get_backend("auto")`,
which always falls back to the fully-offline lexical backend:

| Backend | Extra | RAM | Notes |
|---|---|---|---|
| `lexical` | core | ~0 | Default. RapidFuzz, no downloads. |
| `model2vec` | `nql[semantic]` | ~30MB | Static embeddings, numpy-only, no torch. |
| `fastembed` | `nql[onnx]` | ~150MB | ONNX quantized. |
| `transformer` | `nql[torch]` | ~500MB | sentence-transformers (opt-in only). |
| `llm` | `nql[llm]` | ~0 local | Re-ranks candidates only; never writes SQL. |

## 1. System Architecture Map
NQL operates as a pipeline, moving from **Ambiguous English** to **Verified SQL**.

1.  **Scanner (`nql/scanner.py`):** Introspects the DB (tables, keys, indexes, unique constraints) and builds a `DatabaseSchema`.
2.  **Profiler (`nql/schema/profiler.py`):** Samples values, row counts and numeric/date ranges to power natural filters.
3.  **Matcher (`nql/matcher.py`):** RapidFuzz + N-Grams over schema aliases, profiled values and (optional) plugin synonyms.
4.  **Semantic (`nql/semantic/`):** Pluggable embedding/LLM backends for concept search.
5.  **Planner (`nql/ml_planner.py`):** Primary-entity detection, projection vs filter, value/comparison filters, join gating.
6.  **Graph (`nql/graph.py`):** Dijkstra `JOIN` path discovery with semantic weights.
7.  **Builder (`nql/builder.py`):** Rule-based assembly of the final SQL string.
8.  **Validator (`nql/validator.py`):** SELECT-only security gatekeeper.

## 2. Key Components & Logic Focus

### 🧠 The Semantic Column Resolver (`nql/ml_planner.py`)
This is the "brain" of the engine. It handles cases where a query is ambiguous.
*   *Problem:* If a user says "Show names," and the table has `name`, `father_name`, and `school_name`, which one is picked?
*   *Current Logic:* Uses a scoring weight based on token proximity and exact matches.
*   *Claude Instruction:* "Review the `_semantic_column_resolver` method. It needs to be more robust against 'near-miss' synonyms."

### 🔗 Dijkstra Join Engine (`nql/graph.py`)
Unlike LLMs that guess joins, NQL treats the database as a weighted graph.
*   *Logic:* Tables are nodes; Foreign Keys are edges.
*   *Semantic Weighting:* Edges that match tokens in the user's question are "lighter," making the pathfinder more likely to pick them.

### 🛡️ Multi-Tenant Safety (`nql/engine.py`)
Uses an `EntityResolver` and a `schema_resolver` to ensure that `tenant_id` maps strictly to a specific database schema. **Raw schema names are never accepted from the frontend.**

## 3. Confidence & Ambiguity
*   **Honest confidence (`nql/confidence.py`):** weighted matcher/planner/join score multiplied by a **token-coverage** factor. Unresolved tokens lower confidence; a coverage gate blocks bogus queries from weak fuzzy matches.
*   **Targeted clarification (`engine._detect_concept_ambiguity`):** only clarifies when a single concept ties across multiple tables and no primary table is named (e.g. "director names"). Naming one or more tables is treated as a normal/join query, not ambiguity.

## 4. Remaining Opportunities
*   **Date Resolution:** `nql/date_resolver.py` could better handle relative ranges ("the 3rd Tuesday of last month").
*   **Nested/boolean filters:** `OR`/grouped conditions are not yet modeled.
*   **Embedding cache:** persist computed embeddings per schema hash for instant warm starts.

---

## 5. Core Folder Inventory (Internal Locations)
*   **`nql/api.py`**: Public `NQL` facade (auto-backend, formatters, chat commands).
*   **`nql/engine.py`**: Orchestration, memory wiring, confidence, ambiguity, tenant resolution.
*   **`nql/semantic/`**: Pluggable semantic backends + factory.
*   **`nql/ml_planner.py`**: Intent extraction and semantic resolution.
*   **`nql/matcher.py`**: Fuzzy matching, N-Grams, synonym/value injection.
*   **`nql/graph.py`**: Relationship discovery.
*   **`nql/builder.py`**: SQL string assembly.
*   **`nql/scanner.py`, `nql/schema/profiler.py`**: Introspection and profiling.
*   **`nql/enterprise/memory.py`**: Multi-turn session management.



How to run (restart required)
Terminal 1 — API:

cd /Users/visys/Desktop/nlp2sql
python api/main.py
Terminal 2 — Frontend:

cd /Users/visys/Desktop/nlp2sql/frontend
npm run dev
Or both at once:


./scripts/dev.sh
Then open http://localhost:5173, leave the connection as demo:school, click Connect, and try:

