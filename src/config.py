"""Paths, expected numbers and column names, all in one place."""
import os
import re
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
XES_PATH = ROOT / "data" / "raw" / "BPI_Challenge_2019.xes"
CSV_PATH = ROOT / "data" / "processed" / "raw_events.csv"
SAMPLE_CSV_PATH = ROOT / "data" / "processed" / "raw_events_sample.csv"
SQL_DIR = ROOT / "sql"

EXPECTED_MD5 = "4eb909242351193a61e1c15b9c3cc814"
EXPECTED_EVENTS = 1_595_923
EXPECTED_ITEMS = 251_734

# Attribute names exactly as they appear in the XES file.
CASE_KEYS = [
    "concept:name", "Purchasing Document", "Item", "Item Type",
    "Item Category", "Document Type", "Purch. Doc. Category name",
    "Company", "Source", "Vendor", "Name", "Spend classification text",
    "Spend area text", "Sub spend area text", "GR-Based Inv. Verif.",
    "Goods Receipt",
]
EVENT_KEYS = [
    "concept:name", "time:timestamp", "org:resource", "User",
    "Cumulative net worth (EUR)",
]

# "event index" is ours: the position of the event inside its order item
# (1, 2, 3...). Many events share the same minute, so time alone cannot
# tell us the order in the file.
CSV_COLUMNS = (
    [f"case {k}" for k in CASE_KEYS]
    + ["event index"]
    + [f"event {k}" for k in EVENT_KEYS]
)


def db_column(csv_column: str) -> str:
    """'case Purch. Doc. Category name' -> 'case_purch_doc_category_name'"""
    return re.sub(r"[^a-z0-9]+", "_", csv_column.lower()).strip("_")


def connect() -> psycopg.Connection:
    """Connect using the settings in .env."""
    load_dotenv(ROOT / ".env")
    if not os.getenv("DB_PASSWORD"):
        raise SystemExit("No .env found. Run scripts/setup_db.py first.")
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=os.environ["DB_PORT"],
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=10,
    )
