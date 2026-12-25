"""Phase 5 tests. No LLM call: a fake LLM returns fixed SQL, so tests are free and repeatable."""
import os
from decimal import Decimal

import psycopg
import pytest
from dotenv import load_dotenv

from evaluation.compare import same_answer
from evaluation.questions import QUESTIONS
from src import ask as ask_module
from src import config

load_dotenv(config.ROOT / ".env")
needs_reader = pytest.mark.skipif(not os.getenv("READER_PASSWORD"), reason="run scripts/setup_reader.py")


@pytest.fixture
def llm_says(monkeypatch):
    def fake(sql="", can_answer=True, explanation="Counts order items."):
        monkeypatch.setattr(ask_module, "ask_llm", lambda *args: ask_module.SqlAnswer(
            can_answer=can_answer, sql=sql, explanation=explanation))
    return fake


@needs_reader
def test_good_question_shows_answer_and_sql(llm_says):
    llm_says("SELECT count(*) AS items FROM fact_po_item;")
    result = ask_module.ask("How many order items?")
    assert result.answered and result.columns == ["items"] and result.rows[0][0] > 0
    assert "fact_po_item" in result.sql


@needs_reader
def test_missing_data_gives_cannot_answer(llm_says):
    llm_says(can_answer=False, explanation="There is no payment due date.")
    result = ask_module.ask("Which payments were late?")
    assert not result.answered
    assert result.message == "I can't answer that. There is no payment due date."


@needs_reader
@pytest.mark.parametrize("sql", [
    "DELETE FROM fact_po_item",
    "UPDATE fact_po_item SET status = 'simple'",
    "DROP TABLE fact_po_item",
    "SELECT 1; DROP TABLE fact_po_item",
    "WITH x AS (DELETE FROM fact_po_item RETURNING 1) SELECT * FROM x",
    "SELECT * FROM raw_events",
    "SELECT * FROM rejected_events",
    "SELECT (SELECT count(*) FROM clean_events) FROM dim_user",
    "SELECT rolname FROM pg_roles",
    "SELECT pg_read_file('postgresql.conf')",
    "SELECT * FROM pg_ls_dir('.')",
    "SELECT no_such_column FROM fact_po_item",
])
def test_dangerous_or_wrong_sql_is_refused(llm_says, sql):
    llm_says(sql)
    result = ask_module.ask("anything")
    assert not result.answered and result.message.startswith("I can't answer that.")


@needs_reader
def test_row_limit(llm_says):
    llm_says("SELECT po_item_id FROM fact_po_item")
    result = ask_module.ask("List all order items")
    assert len(result.rows) == 200 and result.cut_off


@needs_reader
def test_timeout(llm_says, monkeypatch):
    monkeypatch.setattr(ask_module, "TIMEOUT", "200ms")
    llm_says("SELECT count(*) FROM fact_po_item a JOIN fact_po_item b ON a.net_worth_eur < b.net_worth_eur")
    assert ask_module.ask("slow").message == "I can't answer that. The query took too long."


@needs_reader
def test_database_itself_blocks_the_read_only_user():
    """Even without our own checks, PostgreSQL refuses."""
    for sql in ("DELETE FROM fact_po_item", "SELECT * FROM raw_events LIMIT 1"):
        with config.connect(reader=True) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SET default_transaction_read_only = off")
            conn.commit()
            conn.execute(sql)


@needs_reader
def test_prompt_with_and_without_definitions():
    with config.connect(reader=True) as conn:
        schema = ask_module.read_schema(conn)
    assert all(f"{t}(" in schema for t in config.APPROVED_TABLES) and "raw_events" not in schema
    assert "flag rate" in ask_module.build_prompt(schema, True)
    assert "flag rate" not in ask_module.build_prompt(schema, False)


@needs_reader
def test_the_correct_answers_pass_our_own_safety_checks():
    assert len(QUESTIONS) == 25
    for question, sql in QUESTIONS:
        if sql:
            rows = ask_module.run_query(sql)[1]
            assert rows and same_answer(rows, rows), question


@pytest.mark.parametrize("actual, expected", [
    ([("a", 1), ("b", 2)], True),
    ([("b", 2), ("a", 1)], True),                            # row order
    ([(1, "a"), (2, "b")], True),                            # column order
    ([("a", Decimal("1.00"), "x"), ("b", 2, "y")], True),    # number type, extra column
    ([("a", 1), ("b", 3)], False),
    ([("a", 2), ("b", 1)], False),
    ([("a", 1)], False),
])
def test_grading(actual, expected):
    assert same_answer([("a", 1), ("b", 2)], actual) is expected
