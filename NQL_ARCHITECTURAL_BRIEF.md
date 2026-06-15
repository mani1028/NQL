# 📄 NQL Project: AI Technical Report & Context Brief

**Project Name:** NQL (Natural Query Language)  
**Framework Goal:** Deterministic, Offline-First NLP-to-SQL for ERP systems.  
**Constraint Profile:** < 300MB RAM, CPU-only, No Hallucinations.

---

## 1. System Architecture Map
NQL operates as a pipeline, moving from **Ambiguous English** to **Verified SQL**.

1.  **Scanner (`nql/scanner.py`):** Introspects the DB and builds a `DatabaseSchema`.
2.  **Matcher (`nql/matcher.py`):** Uses RapidFuzz and N-Grams to find schema entities.
3.  **Planner (`nql/ml_planner.py`):** (CRITICAL) Analyzes intent and resolves semantic conflicts.
4.  **Graph (`nql/graph.py`):** Uses Dijkstra to find optimal `JOIN` paths between matched tables.
5.  **Builder (`nql/builder.py`):** Rule-based assembly of the final SQLAlchemy/SQL string.
6.  **Validator (`nql/validator.py`):** A security gatekeeper to block non-SELECT/destructive queries.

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

## 3. Current Technical Debt & Challenges
*   **Memory vs. Accuracy:** We are currently using a quantized MiniLM. We need to maintain high intent-classification accuracy while staying under the 300MB RAM limit.
*   **Projection Logic:** The system sometimes struggles to differentiate between a `FILTER` (WHERE clause) and a `PROJECTION` (SELECT column).
*   **Date Resolution:** `nql/date_resolver.py` is currently rule-based. It needs better handling of relative date ranges (e.g., "the 3rd Tuesday of last month").

## 4. Claude Analysis Goals
*   **Logic Refactoring:** Improve `nql/ml_planner.py` to handle complex nested filters.
*   **Performance:** Identify bottlenecks in `SemanticMatcher._build_element_list` for large schemas (1000+ columns).
*   **Security:** Audit `nql/validator.py` for edge-case SQL injection patterns (e.g., CTE-based attacks).

---

## 5. Core Folder Inventory (Internal Locations)
*   **`nql/engine.py`**: Orchestration logic and API entry point.
*   **`nql/ml_planner.py`**: Intent extraction and semantic resolution.
*   **`nql/matcher.py`**: Fuzzy matching and N-Gram generation.
*   **`nql/graph.py`**: Relationship discovery.
*   **`nql/builder.py`**: SQL string assembly.
*   **`nql/enterprise/memory.py`**: Multi-turn session management.
