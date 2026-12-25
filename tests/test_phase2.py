"""Phase 2 tests: rejecting bad items and fixing types."""
from datetime import datetime
from decimal import Decimal

import pytest

from src.clean import clean
from src.config import CSV_COLUMNS, SQL_DIR, db_column


@pytest.fixture
def raw(test_conn):
    """Returns a function that adds one order item with the given event times."""
    test_conn.execute((SQL_DIR / "01_raw_events.sql").read_text(encoding="utf-8"))

    def add(item_id, *times, **changes):
        for index, time in enumerate(times, start=1):
            row = {db_column(c): "x" for c in CSV_COLUMNS} | {
                "case_concept_name": item_id, "case_item": "00001",
                "case_gr_based_inv_verif": "false", "case_goods_receipt": "true",
                "event_index": index, "event_time_timestamp": time,
                "event_cumulative_net_worth_eur": "298.0"} | changes
            test_conn.execute(
                f"INSERT INTO raw_events ({', '.join(row)}) "
                f"VALUES ({', '.join(['%s'] * len(row))})", list(row.values()))
    return add


def items(conn, table, column):
    return {r[0] for r in conn.execute(f"SELECT {column} FROM {table}")}


def test_one_bad_event_rejects_the_whole_item(raw, test_conn):
    raw("good", "2018-05-01T10:00:00.000Z", "2019-01-01T10:00:00.000Z")
    raw("old", "1948-01-26T22:59:00.000Z", "2018-05-01T10:00:00.000Z")
    raw("future", "2018-05-01T10:00:00.000Z", "2020-04-09T21:59:00.000Z")
    raw("both", "2001-01-01T10:00:00.000Z", "2020-04-09T21:59:00.000Z")
    clean(test_conn)
    assert items(test_conn, "clean_events", "po_item_id") == {"good"}
    reasons = dict(test_conn.execute(
        "SELECT DISTINCT case_concept_name, reject_reason FROM rejected_events").fetchall())
    assert reasons == {
        "old": "event before 2018",
        "future": "event in 2020 or later",
        "both": "event before 2018 and event in 2020 or later"}
    # The good event of a bad item is kept in the rejected table too.
    assert test_conn.execute("SELECT count(*) FROM rejected_events").fetchone()[0] == 6


def test_exact_boundaries(raw, test_conn):
    raw("last minute of 2017", "2017-12-31T23:59:00.000Z")
    raw("first minute of 2018", "2018-01-01T00:00:00.000Z")
    raw("last minute of 2019", "2019-12-31T23:59:00.000Z")
    raw("first minute of 2020", "2020-01-01T00:00:00.000Z")
    clean(test_conn)
    assert items(test_conn, "clean_events", "po_item_id") == {
        "first minute of 2018", "last minute of 2019"}


def test_time_is_not_shifted_when_the_session_is_in_india(raw, test_conn):
    test_conn.execute("SET timezone TO 'Asia/Kolkata'")
    raw("a", "2018-01-02T22:59:00.000Z")
    clean(test_conn)
    assert items(test_conn, "clean_events", "event_time_utc") == {datetime(2018, 1, 2, 22, 59)}


def test_types(raw, test_conn):
    raw("a", "2018-01-02T22:59:00.000Z",
        event_cumulative_net_worth_eur="2.899453E7", case_spend_area_text=None)
    clean(test_conn)
    row = test_conn.execute("""SELECT net_worth_eur, goods_receipt_expected,
        gr_based_invoice, item_number, spend_area FROM clean_events""").fetchone()
    assert row == (Decimal("28994530"), True, False, "00001", None)


def test_cleaning_twice_gives_the_same_result(raw, test_conn):
    raw("good", "2018-05-01T10:00:00.000Z")
    raw("old", "1948-01-26T22:59:00.000Z")
    clean(test_conn)
    clean(test_conn)
    assert test_conn.execute("SELECT count(*) FROM clean_events").fetchone()[0] == 1
    assert test_conn.execute("SELECT count(*) FROM rejected_events").fetchone()[0] == 1


def test_failed_check_keeps_the_previous_result(raw, test_conn):
    raw("good", "2018-05-01T10:00:00.000Z")
    clean(test_conn)
    raw("problem", "2018-05-01T10:00:00.000Z", event_user="someone else")
    with pytest.raises(ValueError, match="Cleaning check failed"):
        clean(test_conn)
    assert items(test_conn, "clean_events", "po_item_id") == {"good"}
