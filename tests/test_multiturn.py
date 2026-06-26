"""Multi-turn memory and context handling."""


def test_followup_filter_inheritance(nql):
    sid = "mt1"
    r1 = nql.ask("show students", session_id=sid)
    assert len(r1.rows) == 4

    r2 = nql.ask("only female", session_id=sid)
    assert "female" in r2.sql.lower()
    assert len(r2.rows) == 2

    r3 = nql.ask("highest marks", session_id=sid)
    assert "order by" in r3.sql.lower()
    assert "desc" in r3.sql.lower()
    # The female filter should still be in effect.
    assert "female" in r3.sql.lower()
    assert r3.rows[0]["name"] == "Diana"


def test_no_cross_entity_leak(nql):
    sid = "mt2"
    nql.ask("show female students", session_id=sid)
    # Switching primary entity must NOT inherit the student filter.
    r = nql.ask("show active schools", session_id=sid)
    assert "schools" in r.sql.lower()
    assert "gender" not in r.sql.lower()
    assert "marks" not in r.sql.lower()


def test_reset_clears_context(nql):
    sid = "mt3"
    nql.ask("show female students", session_id=sid)
    nql.ask("/reset", session_id=sid)
    ctx = nql.memory.get_context(sid)
    assert ctx.last_table is None
