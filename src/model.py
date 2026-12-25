"""Phase 3: build the star schema and check that every order item is counted."""
import psycopg

from src.config import SQL_DIR
from src.load_raw import print_check


def build_model(conn: psycopg.Connection) -> None:
    """Run the model SQL and its checks in one transaction."""
    with conn.transaction(), conn.cursor() as cur:

        def number(query: str) -> int:
            return cur.execute(query).fetchone()[0]

        cur.execute((SQL_DIR / "03_model.sql").read_text(encoding="utf-8"))

        for table in ("dim_vendor", "dim_user", "dim_date", "fact_po_item"):
            print(f"  {table:<13} {number(f'SELECT count(*) FROM {table}'):>8,} rows")

        statuses = dict(cur.execute(
            "SELECT status, count(*) FROM fact_po_item GROUP BY 1").fetchall())
        rejected = number("SELECT count(DISTINCT case_concept_name) FROM rejected_events")
        print("  status:")
        for status in ("out_of_scope", "open", "simple", "complex"):
            print(f"    {status:<13} {statuses.get(status, 0):>8,}")
        print(f"    {'(rejected)':<13} {rejected:>8,}")

        results = [
            # Every item has exactly one event with index 1.
            print_check("statuses + rejected = all order items",
                        sum(statuses.values()) + rejected,
                        number("SELECT count(*) FROM raw_events WHERE event_index = 1")),
            print_check("events counted in the fact table",
                        number("SELECT coalesce(sum(event_count), 0) FROM fact_po_item"),
                        number("SELECT count(*) FROM clean_events")),
            print_check("simple items missing a date or user", number("""
                SELECT count(*) FROM fact_po_item
                WHERE status = 'simple'
                  AND (goods_receipt_at_utc IS NULL OR goods_received_by IS NULL
                    OR invoice_receipt_at_utc IS NULL OR clear_invoice_at_utc IS NULL)"""), 0),
        ]
        if not all(results):
            raise ValueError("Model check failed. Everything was undone.")
