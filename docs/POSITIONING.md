# NQL — Schema-Aware Deterministic Query Planner

NQL is **not** "another LLM that writes SQL."

It is a **schema-aware, deterministic query planner** that converts natural language into safe SQL through structured reasoning — not token generation.

## The difference

Most NL2SQL systems:

```
Natural Language → LLM → SQL (hope it's correct)
```

NQL:

```
Natural Language
    → Command Parser
    → Semantic Matcher (schema + profiled values)
    → Primary Entity Detection
    → Projection / Filter Classification
    → Join Graph (Dijkstra on FK relationships)
    → Deterministic SQL Builder
    → SELECT-only Validator
    → Results
```

Optional semantic backends (Model2Vec, ONNX, LLM re-rank) improve **understanding** — they never generate SQL directly.

## Three layers (roadmap)

| Layer | Package | What it adds |
|---|---|---|
| **NQL Core** | `pip install nql` | Offline, deterministic, ~50MB, no ML |
| **NQL Semantic** | `nql[semantic]`, `nql[onnx]` | Static/ONNX embeddings for better matching |
| **NQL AI** | `nql[llm]` (future) | LLM re-ranking, query repair, rich explanations |

Users choose the capability tier that fits their deployment.

## Tagline options

- *Schema-Aware Deterministic Query Planner*
- *Ask in English. Get verified SQL.*
- *NL→SQL without the LLM guesswork.*

## For developers

Use explain mode to see **why** a query was planned:

```python
from nql import NQL
db = NQL("sqlite:///app.db")
print(db.explain_plan("show school names"))
```

## For contributors

Accuracy is measured, not claimed. Run:

```bash
python -m evaluation.report
```

See [evaluation/](evaluation/) and [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
