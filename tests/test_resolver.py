import pytest
from nql import ERPBot, Config
from sqlalchemy import create_engine, text
import os

def test_entity_resolution():
    db_file = "resolver_test.db"
    db_url = f"sqlite:///{db_file}"
    if os.path.exists(db_file): os.remove(db_file)
    
    engine = create_engine(db_url)
    with engine.connect() as conn:
        conn.execute(text("CREATE TABLE schools (school_id TEXT PRIMARY KEY, name TEXT)"))
        conn.execute(text("CREATE TABLE students (id INTEGER PRIMARY KEY, school_id TEXT, name TEXT)"))
        conn.execute(text("INSERT INTO schools (school_id, name) VALUES ('SSC1001', 'Silver Oaks')"))
        conn.execute(text("INSERT INTO students (school_id, name) VALUES ('SSC1001', 'Alice')"))
        conn.commit()
    
    bot = ERPBot(db_url)
    
    # Query: "students of silver oak school"
    # Resolver should find 'Silver Oaks' -> 'SSC1001'
    # Planner should see 'students' table and 'school_id' filter
    resp = bot.ask("show students of silver oak school")
    
    # The SQL should filter by the resolved ID
    assert "SSC1001" in resp.sql
    assert "students" in resp.sql.lower()
    assert "JOIN" not in resp.sql # If it correctly identified the direct filter on students.school_id
    
    os.remove(db_file)
