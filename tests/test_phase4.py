"""Phase 4 tests: tiny made-up orders where the right answer is known."""
import pytest

from src import audit
from src.clean import clean
from src.model import build_model

STEPS = ["Create Purchase Order Item", "Record Goods Receipt",
         "Record Invoice Receipt", "Clear Invoice"]


@pytest.fixture
def order(raw):
    """Adds one order. Times look like '05-01 10:00' (month-day hour:minute)."""
    def add(name, ordered="05-01 10:00", received="05-10 10:00", invoiced="05-11 10:00",
            paid="05-20 10:00", price_change=None, extra=None,
            orderer="user_001", receiver="user_002",
            category="3-way match, invoice before GR"):
        events = [[ordered, STEPS[0], orderer], [received, STEPS[1], receiver],
                  [invoiced, STEPS[2], "user_003"], [paid, STEPS[3], "user_004"]]
        if price_change:
            events.append([price_change, "Change Price", "user_005"])
        if extra:
            events.append(extra)
        raw(name, *[{
            "event_time_timestamp": f"2018-{t.replace(' ', 'T')}:00.000Z",
            "event_concept_name": a, "event_user": u, "event_org_resource": u,
        } for t, a, u in sorted(events)], case_item_category=category)
    return add


def flagged(conn, rule):
    if not audit.read_query(audit.RULES_DIR / f"{rule}.sql"):
        pytest.skip(f"{rule} is not written yet")
    clean(conn)
    build_model(conn)
    audit.run_audit(conn)
    return {r[0] for r in conn.execute(
        "SELECT po_item_id FROM audit_findings WHERE rule_name = %s", (rule,))}


def test_rule_1_paid_before_goods(order, test_conn):
    order("paid 5 days early", received="05-20 10:00", paid="05-15 10:00")
    order("paid 2 minutes early, but the day before", received="05-20 00:01", paid="05-19 23:59")
    order("paid earlier on the same day", received="05-20 15:00", paid="05-20 09:00")
    order("paid after goods")
    order("complex: invoice was cancelled", extra=["05-21 10:00", "Cancel Invoice Receipt", "user_003"],
          received="05-20 10:00", paid="05-15 10:00")
    order("consignment paid early", received="05-20 10:00", paid="05-15 10:00", category="Consignment")
    assert flagged(test_conn, "rule_1_paid_before_goods") == {
        "paid 5 days early", "paid 2 minutes early, but the day before"}


def test_rule_2_price_changed(order, test_conn):
    order("changed next week", price_change="05-08 10:00")
    order("changed later on the same day", price_change="05-01 16:00")
    order("never changed")
    order("changed before the order", price_change="04-30 10:00")
    order("consignment changed", price_change="05-08 10:00", category="Consignment")
    assert flagged(test_conn, "rule_2_price_changed") == {
        "changed next week", "changed later on the same day"}


def test_rule_3_same_person(order, test_conn):
    order("same human", receiver="user_001")
    order("different humans")
    order("same batch user", orderer="batch_00", receiver="batch_00")
    order("NONE did both", orderer="NONE", receiver="NONE")
    order("consignment same human", receiver="user_001", category="Consignment")
    assert flagged(test_conn, "rule_3_same_person") == {"same human"}
