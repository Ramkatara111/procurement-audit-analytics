"""Phase 3 tests: status rules, one row per item, dimensions."""
from datetime import date, datetime

import psycopg
import pytest

from src.clean import clean
from src.model import build_model

CREATE = "Create Purchase Order Item"
GOODS = "Record Goods Receipt"
INVOICE = "Record Invoice Receipt"
CLEAR = "Clear Invoice"
SIMPLE = [CREATE, GOODS, INVOICE, CLEAR]


@pytest.fixture
def item(raw):
    """Adds one order item with these activities, one per day from 1 May 2018."""
    def add(item_id, activities, category="3-way match, invoice before GR", users=None):
        users = users or ["user_001"] * len(activities)
        raw(item_id, *[
            {"event_concept_name": a, "event_user": u, "event_org_resource": u,
             "event_time_timestamp": f"2018-05-{day:02d}T10:00:00.000Z",
             "event_cumulative_net_worth_eur": f"{day}.0"}
            for day, (a, u) in enumerate(zip(activities, users), start=1)
        ], case_item_category=category)
    return add


def build(conn):
    clean(conn)
    build_model(conn)


@pytest.mark.parametrize("activities, category, expected", [
    (SIMPLE, "3-way match, invoice before GR", "simple"),
    (SIMPLE, "3-way match, invoice after GR", "simple"),
    (SIMPLE + ["Change Price"], "3-way match, invoice before GR", "simple"),
    (SIMPLE, "2-way match", "out_of_scope"),
    (SIMPLE, "Consignment", "out_of_scope"),
    # First status that fits: out_of_scope wins over open.
    ([CREATE], "Consignment", "out_of_scope"),
    ([CREATE, GOODS, INVOICE], "3-way match, invoice before GR", "open"),
    # Open wins over complex.
    ([CREATE, GOODS, GOODS], "3-way match, invoice before GR", "open"),
    ([CREATE, GOODS, GOODS, INVOICE, CLEAR], "3-way match, invoice before GR", "complex"),
    ([CREATE, INVOICE, CLEAR], "3-way match, invoice before GR", "complex"),
    (SIMPLE + [CLEAR], "3-way match, invoice before GR", "complex"),
    (SIMPLE + ["Cancel Goods Receipt"], "3-way match, invoice before GR", "complex"),
    (SIMPLE + ["Cancel Invoice Receipt"], "3-way match, invoice before GR", "complex"),
    (SIMPLE + ["Cancel Subsequent Invoice"], "3-way match, invoice before GR", "complex"),
])
def test_status(item, test_conn, activities, category, expected):
    item("a", activities, category)
    build(test_conn)
    assert test_conn.execute("SELECT status FROM fact_po_item").fetchall() == [(expected,)]


def test_many_events_become_one_correct_row(item, test_conn):
    item("a", [CREATE, "Change Price", GOODS, INVOICE, "Change Price", CLEAR],
         users=["user_001", "user_009", "batch_00", "user_002", "user_009", "user_003"])
    build(test_conn)
    row = test_conn.execute("""
        SELECT order_date, created_by, goods_received_by, invoice_cleared_by,
               goods_receipt_at_utc, clear_invoice_at_utc, last_price_change_at_utc,
               price_change_count, event_count, net_worth_eur
        FROM fact_po_item""").fetchall()
    assert row == [(date(2018, 5, 1), "user_001", "batch_00", "user_003",
                    datetime(2018, 5, 3, 10), datetime(2018, 5, 6, 10),
                    datetime(2018, 5, 5, 10), 2, 6, 6)]


def test_dimensions(item, test_conn):
    item("a", SIMPLE, users=["user_001", "batch_00", "NONE", "user_001"])
    build(test_conn)
    assert dict(test_conn.execute("SELECT * FROM dim_user").fetchall()) == {
        "user_001": "human", "batch_00": "batch", "NONE": "none"}
    # 2018 and 2019, every day.
    assert test_conn.execute(
        "SELECT count(*), min(date_day), max(date_day) FROM dim_date"
    ).fetchone() == (730, date(2018, 1, 1), date(2019, 12, 31))
    assert test_conn.execute(
        "SELECT is_weekend FROM dim_date WHERE date_day = '2018-05-05'").fetchone() == (True,)


def test_unknown_category_stops_the_build(item, test_conn):
    item("a", SIMPLE, category="4-way match")
    with pytest.raises(psycopg.errors.CheckViolation):
        build(test_conn)


def test_building_twice_gives_the_same_result(item, test_conn):
    item("a", SIMPLE)
    item("b", [CREATE])
    build(test_conn)
    first = test_conn.execute("SELECT * FROM fact_po_item ORDER BY 1").fetchall()
    build_model(test_conn)
    assert test_conn.execute("SELECT * FROM fact_po_item ORDER BY 1").fetchall() == first


def test_rejected_items_are_part_of_the_total(item, raw, test_conn, capsys):
    item("a", SIMPLE)
    raw("old", "1948-01-26T22:59:00.000Z")
    build(test_conn)
    assert "PASS  statuses + rejected = all order items: 2 (expected 2)" in capsys.readouterr().out
