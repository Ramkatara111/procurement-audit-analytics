"""Phase 2: build clean_events and rejected_events, then prove nothing was lost."""
import psycopg

from src.config import SQL_DIR
from src.load_raw import print_check


def clean(conn: psycopg.Connection) -> None:
    """Run the cleaning SQL and its checks in one transaction."""
    with conn.transaction(), conn.cursor() as cur:

        def number(query: str) -> int:
            return cur.execute(query).fetchone()[0]

        cur.execute((SQL_DIR / "02_clean.sql").read_text(encoding="utf-8"))

        raw_items = number("SELECT count(DISTINCT case_concept_name) FROM raw_events")
        raw_events = number("SELECT count(*) FROM raw_events")
        clean_items = number("SELECT count(DISTINCT po_item_id) FROM clean_events")
        clean_events = number("SELECT count(*) FROM clean_events")
        bad_items = number("SELECT count(DISTINCT case_concept_name) FROM rejected_events")
        bad_events = number("SELECT count(*) FROM rejected_events")

        print(f"  clean:    {clean_items:,} order items, {clean_events:,} events")
        print(f"  rejected: {bad_items:,} order items, {bad_events:,} events")
        cur.execute("""SELECT reject_reason, count(DISTINCT case_concept_name)
                       FROM rejected_events GROUP BY 1 ORDER BY 2 DESC""")
        for reason, items in cur.fetchall():
            print(f"            {items:,} x {reason}")

        results = [
            print_check("clean + rejected order items", clean_items + bad_items, raw_items),
            print_check("clean + rejected events", clean_events + bad_events, raw_events),
            print_check("clean events outside 2018-2019", number("""
                SELECT count(*) FROM clean_events
                WHERE event_time_utc < '2018-01-01' OR event_time_utc >= '2020-01-01'"""), 0),
            # Turn the clean values back into text or numbers and compare with raw.
            print_check("times or amounts changed by cleaning", number("""
                SELECT count(*)
                FROM clean_events c
                JOIN raw_events r ON r.case_concept_name = c.po_item_id
                                 AND r.event_index = c.event_index
                WHERE to_char(c.event_time_utc, 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
                          <> r.event_time_timestamp
                   OR c.net_worth_eur <> r.event_cumulative_net_worth_eur::numeric"""), 0),
            # We keep only one of these two columns, so they must be identical.
            print_check("rows where User differs from org:resource", number("""
                SELECT count(*) FROM raw_events
                WHERE event_user IS DISTINCT FROM event_org_resource"""), 0),
        ]
        if not all(results):
            raise ValueError("Cleaning check failed. Everything was undone.")
