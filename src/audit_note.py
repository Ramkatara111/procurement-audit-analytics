"""Phase 6: the LLM explains an order that SQL already flagged.

SQL decides what is flagged. The LLM only puts the facts into words, and every
date, number and id in its text is checked against the database.
"""
import re
from datetime import date, datetime

from pydantic import BaseModel

from src.config import connect
from src.llm import ask_llm

RULE_TEXT = {
    "rule_1_paid_before_goods": "The invoice was paid on an earlier day than the goods receipt.",
    "rule_2_price_changed": "The price was changed after the order was created.",
    "rule_3_same_person": "The same person created the order and recorded the goods receipt.",
    "rule_4_ordered_after_invoice": "The order was created on a later day than the date on the vendor's invoice.",
}

INSTRUCTIONS = """You write a short audit note about one purchase order item.
SQL rules already flagged it. You only explain it to an auditor in simple English.

Rules:
- Use only the facts given. Do not add, calculate or guess any date, number, name or reason.
- Write every date as YYYY-MM-DD and every number and id exactly as in the facts.
- Write no other numbers, not even as words or in a list.
- Do not say that it is fraud, an error or a violation. Say that it needs a check.
- what_happened: two or three sentences.
- what_to_check: one or two sentences on which documents the auditor should look at.
"""

FORBIDDEN = ["fraud", "illegal", "crime", "criminal", "guilty", "theft", "stole", "violation", "violated"]
NUMBER_WORDS = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
                "eleven", "twelve", "dozen", "hundred", "thousand", "million"]


class Note(BaseModel):
    what_happened: str
    what_to_check: str


def get_facts(po_item_id: str) -> dict | None:
    """Read the facts of a flagged order item, or None if SQL did not flag it."""
    with connect(reader=True) as conn:
        cur = conn.execute("""
            SELECT f.po_item_id, f.vendor_id, f.item_category,
                   f.created_at_utc::date          AS order_date,
                   f.created_by                    AS ordered_by,
                   f.vendor_invoice_at_utc::date   AS vendor_invoice_date,
                   f.goods_receipt_at_utc::date    AS goods_receipt_date,
                   f.goods_received_by,
                   f.invoice_receipt_at_utc::date  AS invoice_receipt_date,
                   f.clear_invoice_at_utc::date    AS payment_date,
                   f.price_change_count,
                   f.last_price_change_at_utc::date AS last_price_change_date,
                   CASE WHEN f.clear_invoice_at_utc::date < f.goods_receipt_at_utc::date
                        THEN f.goods_receipt_at_utc::date - f.clear_invoice_at_utc::date
                   END AS days_paid_before_goods,
                   CASE WHEN f.created_at_utc::date > f.vendor_invoice_at_utc::date
                        THEN f.created_at_utc::date - f.vendor_invoice_at_utc::date
                   END AS days_ordered_after_invoice,
                   array_agg(a.rule_name ORDER BY a.rule_name) AS rules
            FROM fact_po_item f
            JOIN audit_findings a USING (po_item_id)
            WHERE f.po_item_id = %s
            GROUP BY f.po_item_id""", (po_item_id,))
        row = cur.fetchone()
        if row is None:
            return None
        facts = dict(zip([c.name for c in cur.description], row))
    facts["flagged_because"] = [RULE_TEXT[r] for r in facts.pop("rules")]
    return {k: v for k, v in facts.items() if v is not None}


def check_note(text: str, facts: dict) -> list[str]:
    """Return every problem in the text. An empty list means it passed."""
    problems = []
    dates = {v.isoformat() for v in facts.values() if isinstance(v, date) and not isinstance(v, datetime)}
    numbers = {str(v) for v in facts.values() if isinstance(v, int)}
    names = {str(v) for k, v in facts.items() if k in
             ("po_item_id", "vendor_id", "item_category", "ordered_by", "goods_received_by")}

    if "3-way match" in str(facts.get("item_category")):
        names.add("3-way match")  # a short form of the category is fine

    # Remove known ids first, so the digits inside them are not checked again.
    rest = text
    for name in sorted(names, key=len, reverse=True):
        rest = re.sub(rf"(?<![\w-]){re.escape(name)}(?![\w-])", " ", rest)
    for found in re.findall(r"\d{4}-\d{2}-\d{2}", rest):
        if found not in dates:
            problems.append(f"date not in the database: {found}")
    rest = re.sub(r"\d{4}-\d{2}-\d{2}", " ", rest)
    for found in re.findall(r"\w*\d[\w.,]*", rest):
        if found.rstrip(".,") not in numbers:
            problems.append(f"number or id not in the database: {found.rstrip('.,')}")
    words = set(re.findall(r"[a-z]+", rest.lower()))
    problems += [f"number written as a word: {w}" for w in NUMBER_WORDS if w in words]
    problems += [f"word not allowed: {w}" for w in FORBIDDEN if w in words]
    return problems


def write_note(po_item_id: str) -> tuple[dict, Note | None, list[str]]:
    """Return facts, note and problems. A note that fails the check is not returned."""
    facts = get_facts(po_item_id)
    if facts is None:
        raise ValueError("This order item was not flagged by any SQL rule.")
    lines = "\n".join(f"- {k}: {'; '.join(v) if isinstance(v, list) else v}" for k, v in facts.items())
    problems: list[str] = []
    for _ in range(2):  # one retry if the first note fails the check
        note = ask_llm(INSTRUCTIONS, f"Facts:\n{lines}", Note)
        problems = check_note(f"{note.what_happened}\n{note.what_to_check}", facts)
        if not problems:
            return facts, note, []
    return facts, None, problems
