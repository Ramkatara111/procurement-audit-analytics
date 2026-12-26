"""Phases 2 and 3: run dbt to clean the data and build the star schema.

dbt builds and tests everything in a separate schema. Only if every test passes
are the new tables moved into place, all in one transaction.
"""
import os

import psycopg
from dbt.cli.main import dbtRunner
from dotenv import load_dotenv

from src.config import ROOT

DBT_DIR = ROOT / "dbt"
# The fact table first: dropped and moved in this order.
TABLES = ["fact_po_item", "dim_vendor", "dim_user", "dim_date", "clean_events", "rejected_events"]


def build(schema: str) -> str:
    """Build and test all tables in '<schema>_dbt'. Returns the name of that schema."""
    load_dotenv(ROOT / ".env")
    os.environ["DBT_RAW_SCHEMA"] = schema
    os.environ["DBT_BUILD_SCHEMA"] = f"{schema}_dbt"
    print("  dbt is working. The full data takes about 2 minutes, please wait...", flush=True)
    run = dbtRunner().invoke(["--quiet", "build", "--project-dir", str(DBT_DIR),
                              "--profiles-dir", str(DBT_DIR)])
    if run.exception:
        raise run.exception
    status = [str(r.status) for r in run.result.results]
    print(f"  dbt: {status.count('success')} tables built, {status.count('pass')} tests passed")
    if not run.success:
        bad = [r.node.name for r in run.result.results if str(r.status) in ("fail", "error")]
        raise ValueError(f"dbt check failed: {', '.join(bad)}. The old tables were not changed.")
    return f"{schema}_dbt"


def transform(conn: psycopg.Connection) -> None:
    schema = conn.execute("SELECT current_schema()").fetchone()[0]
    new = build(schema)
    with conn.transaction():
        for table in TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {schema}.{table}")
            conn.execute(f"ALTER TABLE {new}.{table} SET SCHEMA {schema}")
        conn.execute(f"DROP SCHEMA {new} CASCADE")   # only bad_items is left in it

    for table in TABLES:
        rows = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"  {table:<15} {rows:>9,} rows")
    print("  status:")
    for status, items in conn.execute("""
            SELECT status, count(*) FROM fact_po_item GROUP BY 1
            UNION ALL SELECT '(rejected)', count(DISTINCT case_concept_name) FROM rejected_events
            ORDER BY 2 DESC"""):
        print(f"    {status:<13} {items:>9,}")
