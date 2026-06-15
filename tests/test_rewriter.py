import pytest
from nql import ERPBot, Config
from nql.plugins import SchoolERPPlugin
from sqlalchemy import create_engine, text
import os

def test_query_rewriting_context():
    db_file = "rewriter_test.db"
    db_url = f"sqlite:///{db_file}"
    if os.path.exists(db_file): os.remove(db_file)
    
    engine = create_engine(db_url)
    with engine.connect() as conn:
        conn.execute(text("CREATE TABLE schools (school_id TEXT PRIMARY KEY, name TEXT, status TEXT)"))
        conn.execute(text("INSERT INTO schools (school_id, name, status) VALUES ('SSC1001', 'Silver Oaks', 'active')"))
        conn.commit()
    
    bot = ERPBot(db_url)
    bot.register_plugin(SchoolERPPlugin()) # Register plugin for intents
    
    session_id = "rewriter_sess"
    
    # 1. Base Query
    bot.ask("show schools", session_id=session_id)
    
    # 2. Fragment Query: "only names"
    resp = bot.ask("only names", session_id=session_id)
    assert "SELECT schools.name" in resp.sql or "name" in resp.sql
    
    # 3. Fragment Query: "only ids"
    resp2 = bot.ask("only ids", session_id=session_id)
    assert "school_id" in resp2.sql
    
    # 4. Fragment Query: "active ones"
    resp3 = bot.ask("active ones", session_id=session_id)
    assert "status = 'active'" in resp3.sql.lower()
    
    os.remove(db_file)
