"""Try a SQL file safely: read-only, stops after 60 seconds, shows 10 rows.

    .venv\\Scripts\\python.exe scripts\\run_sql.py sql\\rules\\rule_1_paid_before_goods.sql
"""
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.audit import read_query  # noqa: E402
from src.config import connect  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    query = read_query(Path(sys.argv[1]))
    if not query:
        raise SystemExit("The file has no SQL yet, only comments.")
    with connect() as conn:
        conn.read_only = True
        try:
            conn.execute("SET statement_timeout = '60s'")
            cur = conn.execute(query)
            if cur.description is None:
                raise SystemExit("This is not a SELECT, so there is nothing to show.")
            rows = cur.fetchall()
        except psycopg.Error as error:
            raise SystemExit(f"SQL error: {error}")
    print(" | ".join(c.name for c in cur.description))
    for row in rows[:10]:
        print(" | ".join(str(v) for v in row))
    print(f"\n{len(rows):,} rows in total" + (", first 10 shown" if len(rows) > 10 else ""))


if __name__ == "__main__":
    main()
