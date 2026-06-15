import pytest
import os
from unittest.mock import MagicMock
from nql import ERPBot, Config
from nql.models import DatabaseSchema
from sqlalchemy import create_engine, text

def test_tenant_isolation_logic():
    def my_resolver(tenant_id: str) -> str:
        return f"school_{tenant_id}"

    config = Config(schema_resolver=my_resolver, enable_cache=False)
    bot = ERPBot("sqlite:///:memory:", config=config)
    
    mock_schema = DatabaseSchema(tables=[], schema_name="mocked")
    bot.scanner.scan = MagicMock(return_value=mock_schema)
    bot.scanner.get_schema_hash = MagicMock(return_value="abc")
    
    resp = bot.ask("show students", tenant_id="42")
    
    assert "school_42" in bot._schema_instances
    assert bot.scanner.scan.called
    assert bot.scanner.scan.call_args[0][0] == "school_42"

def test_semantic_column_ranking():
    db_file = "ranking_test.db"
    db_url = f"sqlite:///{db_file}"
    if os.path.exists(db_file): os.remove(db_file)
    
    engine = create_engine(db_url)
    with engine.connect() as conn:
        conn.execute(text("CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT, father_name TEXT, email_address TEXT)"))
        conn.execute(text("INSERT INTO students (name, father_name) VALUES ('Alice', 'John')"))
        conn.commit()
    
    bot = ERPBot(db_url, config=Config(enable_cache=False))
    
    resp = bot.ask("show names")
    assert "students.name" in resp.sql
    assert "father_name" not in resp.sql
    
    resp2 = bot.ask("show father names")
    assert "students.father_name" in resp2.sql
    
    os.remove(db_file)

def test_pending_fees_intent():
    db_file = "fees_test.db"
    db_url = f"sqlite:///{db_file}"
    if os.path.exists(db_file): os.remove(db_file)
    
    engine = create_engine(db_url)
    with engine.connect() as conn:
        conn.execute(text("CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT)"))
        # Explicit FK
        conn.execute(text("CREATE TABLE fees (id INTEGER PRIMARY KEY, student_id INTEGER, status TEXT, amount INTEGER, FOREIGN KEY(student_id) REFERENCES students(id))"))
        conn.execute(text("INSERT INTO students (name) VALUES ('Alice')"))
        conn.execute(text("INSERT INTO fees (student_id, status, amount) VALUES (1, 'Pending', 500)"))
        conn.commit()
    
    from nql.plugins import SchoolERPPlugin
    bot = ERPBot(db_url, config=Config(enable_cache=False))
    bot.register_plugin(SchoolERPPlugin())
    
    # DEBUG: Check table names bot sees
    report = bot.schema_report()
    print(f"DEBUG Tables found: {[t.name for t in bot._schema_instances['default']['schema'].tables]}")
    
    resp = bot.ask("students with pending fees")
    
    if resp.error:
        print(f"DEBUG Error: {resp.error}")
        print(f"DEBUG SQL: {resp.sql}")
        
    assert "students" in resp.sql.lower()
    assert "fees" in resp.sql.lower()
    assert "status = 'Pending'" in resp.sql or "status='Pending'" in resp.sql.replace(" ", "")
    
    os.remove(db_file)
