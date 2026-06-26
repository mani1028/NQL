"""NQL quick-start example.

Run against any SQLite/Postgres/MySQL database. This demo uses generic English
that maps directly to the schema (no domain plugin required), then shows how an
optional plugin adds domain synonyms.
"""
from nql import NQL, Config

# 1. Connect — auto-selects the best installed semantic backend (offline-safe).
bot = NQL("sqlite:///school_demo.db", config=Config(default_limit=50))

print("Active backend:", bot.active_backend)

# 2. Basic query
print("\n--- Basic Query ---")
print(bot.ask("show all students").sql)

# 3. Projection (column selection)
print("\n--- Projection ---")
print(bot.ask("show student names").sql)

# 4. Filtering from real data values (no hardcoded synonyms)
print("\n--- Value Filter ---")
print(bot.ask("show female students").sql)

# 5. Numeric comparison
print("\n--- Comparison ---")
print(bot.ask("students with marks over 90").sql)

# 6. Multi-turn conversation
print("\n--- Multi-Turn ---")
sid = "demo_user"
bot.ask("show students", session_id=sid)
print(bot.ask("only female", session_id=sid).sql)
print(bot.ask("highest marks", session_id=sid).sql)

# 7. Output formats
print("\n--- Markdown ---")
print(bot.markdown("show students"))

# 8. Optional domain plugin (adds synonyms like pupil -> student)
print("\n--- With Plugin ---")
from nql.plugins import SchoolERPPlugin
bot_plugin = NQL("sqlite:///school_demo.db", config=Config(plugins=[SchoolERPPlugin()]))
print(bot_plugin.ask("show pupils").sql)
