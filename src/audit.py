"""Phase 4: run the audit rules in sql/rules and save the flagged order items."""
from pathlib import Path

import psycopg

from src.config import SQL_DIR
from src.load_raw import print_check

RULES_DIR = SQL_DIR / "rules"
RULES = ["rule_1_paid_before_goods", "rule_2_price_changed", "rule_3_same_person",
         "rule_4_ordered_after_invoice"]


def read_query(path: Path) -> str:
    """Return the SQL without comment lines and the final semicolon."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    code = "\n".join(x for x in lines if not x.strip().startswith("--"))
    return code.strip().rstrip(";").strip()


def run_audit(conn: psycopg.Connection) -> list[str]:
    """Fill audit_findings and audit_priority. Returns the rules that are not written yet."""
    todo = []
    with conn.transaction(), conn.cursor() as cur:
        cur.execute((SQL_DIR / "04_audit_findings.sql").read_text(encoding="utf-8"))
        simple = cur.execute(
            "SELECT count(*) FROM fact_po_item WHERE status = 'simple'").fetchone()[0]

        for rule in RULES:
            query = read_query(RULES_DIR / f"{rule}.sql")
            if not query:
                print(f"  TODO  {rule}: not written yet")
                todo.append(rule)
                continue
            cur.execute(f"INSERT INTO audit_findings "
                        f"SELECT '{rule}', q.po_item_id FROM (\n{query}\n) AS q")
            share = 100 * cur.rowcount / simple if simple else 0
            print(f"  {rule}: {cur.rowcount:,} of {simple:,} simple items ({share:.2f}%)")

        not_simple = cur.execute("""
            SELECT count(*) FROM audit_findings a
            LEFT JOIN fact_po_item f USING (po_item_id)
            WHERE f.status IS DISTINCT FROM 'simple'""").fetchone()[0]
        if not print_check("flagged items that are not simple", not_simple, 0):
            raise ValueError("A rule flagged items that are not simple. Everything was undone.")

        cur.execute((SQL_DIR / "04_audit_priority.sql").read_text(encoding="utf-8"))
        flagged = cur.execute("SELECT count(DISTINCT po_item_id) FROM audit_findings").fetchone()[0]
        levels = dict(cur.execute("SELECT priority, count(*) FROM audit_priority GROUP BY 1").fetchall())
        print("  check first: " + ", ".join(f"{levels.get(p, 0):,} {p}" for p in ("high", "medium", "low")))
        if not print_check("ranked items = flagged items", sum(levels.values()), flagged):
            raise ValueError("Some flagged items have no rank. Everything was undone.")

        # Rebuilt tables need the read-only rights again, if that user exists.
        if cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'procurement_reader'").fetchone():
            if cur.execute("SELECT current_schema()").fetchone()[0] == "public":
                cur.execute((SQL_DIR / "05_reader_grants.sql").read_text(encoding="utf-8"))
                print("  read-only rights set for procurement_reader")
    return todo
