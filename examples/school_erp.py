from nql import ERPBot, Config
from nql.plugins import SchoolERPPlugin

# 1. Initialize Bot with professional config
config = Config(
    default_limit=50,
    enable_explain=True,
    confidence_auto=0.8
)

bot = ERPBot(
    connection_url="sqlite:///school_demo.db",
    config=config
)

# 2. Register Domain Plugin for synonyms
bot.register_plugin(SchoolERPPlugin())

# 3. Simple Usage
print("\n--- Basic Query ---")
resp = bot.ask("Show all students")
print(f"SQL: {resp.sql}")

print("\n--- Projection Engine (Phase 2) ---")
resp = bot.ask("only student names")
print(f"SQL: {resp.sql}") # Expected: SELECT name FROM students

print("\n--- Multi-Turn Conversation (Phase 4) ---")
session_id = "demo_user"
bot.ask("Show students", session_id=session_id)
resp = bot.ask("only girls", session_id=session_id)
print(f"Turn 2 SQL: {resp.sql}") # Expected filter on gender

resp = bot.ask("above 90 marks", session_id=session_id)
print(f"Turn 3 SQL: {resp.sql}") # Expected filter on gender AND marks

# 4. Explain Mode
print("\n--- Explain Mode ---")
resp = bot.ask("top 10 students by marks", explain=True)
print(f"Explanation: {resp.explanation}")

# 5. Schema Health Report
print("\n--- Schema Health ---")
report = bot.schema_report()
print(f"Tables: {report['tables']}, Aliases: {report['aliases']}")
