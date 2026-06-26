# Spider — planned corpus

Status: **not yet implemented**

[Spider](https://yale-lily.github.io/spider) is the standard cross-domain NL2SQL benchmark (200+ databases, 10k+ questions).

Integration plan:

1. Subset of 5–10 SQLite Spider databases
2. Map NQL's deterministic planner output against Spider gold SQL (structural match, not exact string)
3. Report accuracy separately from internal corpora (Spider is harder and uses different conventions)

NQL's value proposition on Spider: **safe, offline, deterministic** — not necessarily highest raw accuracy vs LLMs.
