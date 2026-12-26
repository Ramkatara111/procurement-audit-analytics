"""Shared test setup."""
import os

import pytest
from dotenv import load_dotenv

from src import config
from src.config import CSV_COLUMNS, SQL_DIR, db_column


@pytest.fixture
def test_conn():
    """A connection that works in a temporary schema, never on the real tables."""
    load_dotenv(config.ROOT / ".env")
    if not os.getenv("DB_PASSWORD"):
        pytest.skip("no database login: run scripts/setup_db.py")
    with config.connect() as conn:
        conn.autocommit = True
        conn.execute("DROP SCHEMA IF EXISTS test_pipeline CASCADE")
        conn.execute("CREATE SCHEMA test_pipeline")
        conn.execute("SET search_path TO test_pipeline")
        yield conn
        conn.execute("DROP SCHEMA test_pipeline CASCADE")


@pytest.fixture
def raw(test_conn):
    """Returns a function that adds one order item to raw_events.

    Each event is a time, or a dict of column values for that event.
    Keyword arguments apply to every event of the item.
    """
    test_conn.execute((SQL_DIR / "01_raw_events.sql").read_text(encoding="utf-8"))

    def add(item_id, *events, **changes):
        for index, event in enumerate(events, start=1):
            if isinstance(event, str):
                event = {"event_time_timestamp": event}
            row = {db_column(c): "x" for c in CSV_COLUMNS} | {
                "case_concept_name": item_id, "case_item": "00001",
                "case_gr_based_inv_verif": "false", "case_goods_receipt": "true",
                "event_index": index, "event_cumulative_net_worth_eur": "298.0",
            } | changes | event
            test_conn.execute(
                f"INSERT INTO raw_events ({', '.join(row)}) "
                f"VALUES ({', '.join(['%s'] * len(row))})", list(row.values()))
    return add
