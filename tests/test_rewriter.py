"""Generic follow-up query rewriting (no hardcoded domain aliases)."""
from nql.enterprise.memory import QueryRewriter
from nql.models import SessionContext


def test_rewrite_only_fragment():
    ctx = SessionContext(last_table="schools")
    out = QueryRewriter.rewrite("only names", ctx)
    assert "schools" in out.lower()
    assert "names" in out.lower()


def test_rewrite_no_context_passthrough():
    ctx = SessionContext()
    assert QueryRewriter.rewrite("only names", ctx) == "only names"


def test_rewrite_full_query_untouched():
    ctx = SessionContext(last_table="schools")
    q = "show all students with marks over 90"
    assert QueryRewriter.rewrite(q, ctx) == q


def test_followup_projection(nql):
    sid = "rw1"
    nql.ask("show schools", session_id=sid)
    r = nql.ask("only names", session_id=sid)
    assert "name" in r.sql.lower()
    assert "schools" in r.sql.lower()
