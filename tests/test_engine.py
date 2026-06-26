"""Core engine behavior — fully offline (lexical backend, no downloads)."""


def test_list_basic(nql):
    r = nql.ask("show schools")
    assert r.error is None
    assert "schools" in r.sql.lower()
    assert len(r.rows) == 3
    assert r.confidence > 0.5


def test_count(nql):
    r = nql.ask("count students")
    assert r.error is None
    assert "count(*)" in r.sql.lower()
    assert r.rows[0][list(r.rows[0].keys())[0]] == 4


def test_numeric_comparison_filter(nql):
    r = nql.ask("students with marks over 80")
    assert r.error is None
    assert ">" in r.sql
    names = {row["name"] for row in r.rows}
    assert names == {"Alice", "Charlie", "Diana"}


def test_value_filter_from_profile(nql):
    # "Female" is a real profiled value -> generic, no hardcoded synonyms.
    r = nql.ask("show female students")
    assert "gender" in r.sql.lower()
    assert "female" in r.sql.lower()
    assert len(r.rows) == 2


def test_city_value_filter(nql):
    r = nql.ask("schools in Delhi")
    assert "city" in r.sql.lower()
    assert "delhi" in r.sql.lower()
    assert len(r.rows) == 1


def test_no_match_returns_error(nql):
    r = nql.ask("what is the weather like today")
    assert r.error is not None
    assert r.confidence == 0.0


def test_select_only_safety(nql):
    # Even if a destructive verb appears, only SELECT is ever generated.
    r = nql.ask("drop schools")
    assert r.sql == "" or r.sql.lower().startswith("select")


def test_no_guessed_filter(nql):
    # "named" must not become a bogus equality (name = 'named').
    r = nql.ask("students named Alice")
    assert "= 'named'" not in r.sql
    assert "alice" in r.sql.lower()
