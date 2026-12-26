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
            paid="05-20 10:00", vendor_invoice="05-09 23:59", price_change=None, extra=None,
            orderer="user_001", receiver="user_002",
            category="3-way match, invoice before GR"):
        events = [[ordered, STEPS[0], orderer], [received, STEPS[1], receiver],
                  [invoiced, STEPS[2], "user_003"], [paid, STEPS[3], "user_004"]]
        if vendor_invoice:
            events.append([vendor_invoice, "Vendor creates invoice", "NONE"])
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


def test_rule_4_ordered_after_invoice(order, test_conn):
    order("ordered a week later", vendor_invoice="04-24 23:59")
    order("ordered the next day", vendor_invoice="04-30 23:59")
    order("same day", vendor_invoice="05-01 00:01")
    order("normal: invoice after order")
    order("no vendor invoice date", vendor_invoice=None)
    order("consignment", vendor_invoice="04-24 23:59", category="Consignment")
    assert flagged(test_conn, "rule_4_ordered_after_invoice") == {
        "ordered a week later", "ordered the next day"}


def test_check_first_list(order, test_conn):
    early = dict(received="06-20 10:00", paid="05-15 10:00")          # paid 36 days early
    order("two rules, long gap", receiver="user_001", **early)         # 3 + 2 + 1
    order("paid 5 days early", received="05-20 10:00", paid="05-15 10:00")   # 3
    order("ordered 30 days late", vendor_invoice="04-01 23:59")        # 2, no extra point
    order("ordered 31 days late", vendor_invoice="03-31 23:59")        # 2 + 1
    order("same person", receiver="user_001")                          # 2
    order("price A", price_change="05-08 10:00")                       # 1
    order("price B", price_change="05-08 10:00")                       # 1, same rank as A
    order("clean")
    flagged(test_conn, "rule_1_paid_before_goods")
    rows = test_conn.execute("""SELECT po_item_id, check_rank, risk_score, priority
                                FROM audit_priority ORDER BY check_rank, po_item_id""").fetchall()
    assert rows == [
        ("two rules, long gap", 1, 6, "high"),
        ("ordered 31 days late", 2, 3, "medium"),
        ("paid 5 days early", 3, 3, "medium"),
        ("ordered 30 days late", 4, 2, "medium"),
        ("same person", 5, 2, "medium"),
        ("price A", 6, 1, "low"),
        ("price B", 6, 1, "low"),
    ]
    reasons = test_conn.execute(
        "SELECT reasons FROM audit_priority WHERE check_rank = 1").fetchone()[0]
    assert reasons == "Paid before goods arrived; Same person ordered and received"
