"""Phase 6 tests: a note with a wrong date, number or id must never be shown."""
from datetime import date

import pytest

from src import audit_note

FACTS = {
    "po_item_id": "4507000001_00010", "vendor_id": "vendorID_0136",
    "item_category": "3-way match, invoice before GR",
    "order_date": date(2018, 5, 1), "ordered_by": "user_001",
    "goods_receipt_date": date(2018, 5, 20), "goods_received_by": "user_002",
    "payment_date": date(2018, 5, 15), "days_paid_before_goods": 5, "price_change_count": 0,
    "flagged_because": ["The invoice was paid on an earlier day than the goods receipt."],
}
GOOD = ("Item 4507000001_00010 from vendorID_0136 was paid on 2018-05-15, 5 days before "
        "the goods arrived on 2018-05-20. It is a 3-way match, invoice before GR.")


def test_correct_note_passes():
    assert audit_note.check_note(GOOD, FACTS) == []


@pytest.mark.parametrize("right, wrong", [
    ("2018-05-15", "2018-05-16"),
    ("5 days", "6 days"),
    ("5 days", "15 days"),
    ("5 days", "five days"),
    ("vendorID_0136", "vendorID_0137"),
    ("vendorID_0136", "vendorID_01361"),
    ("4507000001_00010", "4507000001_00020"),
    ("was paid on 2018-05-15", "was paid on 15 May 2018"),
    ("It is a", "This is fraud. It is a"),
    ("It is a", "It cost 298.0 euros. It is a"),
])
def test_wrong_note_is_caught(right, wrong):
    assert right in GOOD
    assert audit_note.check_note(GOOD.replace(right, wrong, 1), FACTS) != []


def write(monkeypatch, *texts):
    notes = iter(texts)
    calls = []

    def fake(system, user, kind):
        calls.append(user)
        return audit_note.Note(what_happened=next(notes), what_to_check="Check the receipt.")
    monkeypatch.setattr(audit_note, "ask_llm", fake)
    monkeypatch.setattr(audit_note, "get_facts", lambda item: FACTS)
    return audit_note.write_note("x"), calls


def test_bad_note_is_retried_once(monkeypatch):
    (_, note, problems), calls = write(monkeypatch, GOOD.replace("5 days", "9 days"), GOOD)
    assert note.what_happened == GOOD and problems == [] and len(calls) == 2


def test_note_that_fails_twice_is_not_returned(monkeypatch):
    bad = GOOD.replace("5 days", "9 days")
    (_, note, problems), _ = write(monkeypatch, bad, bad)
    assert note is None and "9" in problems[0]


def test_item_that_sql_did_not_flag_gets_no_note(monkeypatch):
    monkeypatch.setattr(audit_note, "get_facts", lambda item: None)
    monkeypatch.setattr(audit_note, "ask_llm", lambda *a: pytest.fail("the LLM must not be called"))
    with pytest.raises(ValueError, match="not flagged"):
        audit_note.write_note("x")
