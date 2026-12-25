"""Phase 1, step 2: load the CSV into the PostgreSQL table raw_events."""
import csv
from pathlib import Path

import psycopg
from psycopg import sql

from src.config import SQL_DIR, db_column

CHUNK_BYTES = 4 * 1024 * 1024  # send 4 MB at a time


def print_check(name: str, actual: int, expected: int) -> bool:
    ok = actual == expected
    print(f"  {'PASS' if ok else 'FAIL'}  {name}: {actual:,} (expected {expected:,})")
    return ok


def load(conn: psycopg.Connection, csv_path: Path,
         expected_items: int, expected_events: int) -> None:
    """Replace the contents of raw_events with the CSV, then check the counts.

    Everything is one transaction: if the load or a check fails, PostgreSQL
    undoes it all and the previous data stays as it was.
    """
    with open(csv_path, encoding="utf-8", newline="") as f:
        columns = [db_column(c) for c in next(csv.reader(f))]
    copy_command = sql.SQL(
        "COPY raw_events ({}) FROM STDIN WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')"
    ).format(sql.SQL(", ").join(map(sql.Identifier, columns)))

    with conn.transaction(), conn.cursor() as cur:
        cur.execute((SQL_DIR / "01_raw_events.sql").read_text(encoding="utf-8"))
        cur.execute("TRUNCATE raw_events")
        with open(csv_path, "rb") as f, cur.copy(copy_command) as copy:
            while chunk := f.read(CHUNK_BYTES):
                copy.write(chunk)

        cur.execute("SELECT count(DISTINCT case_concept_name), count(*) FROM raw_events")
        items, events = cur.fetchone()
        results = [
            print_check("order items", items, expected_items),
            print_check("events", events, expected_events),
        ]
        if not all(results):
            raise ValueError("Count check failed. The load was undone.")
