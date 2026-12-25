"""One-time setup: create the read-only database user for the app and Power BI.

You type the 'postgres' admin password in a small window. It is never saved.
The new user gets a random password, which is added to .env (not in git).
"""
import secrets
import sys
from pathlib import Path

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.setup_db import DB_NAME, ENV_PATH, HOST, PORT, ask_password  # noqa: E402

READER = "procurement_reader"


def main() -> None:
    env = ENV_PATH.read_text(encoding="utf-8") if ENV_PATH.exists() else ""
    if not env:
        raise SystemExit("Run scripts/setup_db.py first.")
    if "READER_PASSWORD=" in env:
        raise SystemExit("The read-only user is already set up. Nothing changed.")

    print("Type the 'postgres' password in the small window that opens.", flush=True)
    for attempt in range(3):
        try:
            conn = psycopg.connect(host=HOST, port=PORT, dbname=DB_NAME, user="postgres",
                                   password=ask_password(), autocommit=True)
            break
        except psycopg.OperationalError:
            print("Could not log in. Check the password and try again.", flush=True)
    else:
        raise SystemExit("Setup stopped after 3 tries. Nothing changed.")

    password = secrets.token_urlsafe(18)
    role = sql.Identifier(READER)
    with conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (READER,))
        action = "ALTER" if cur.fetchone() else "CREATE"
        cur.execute(sql.SQL(action + " ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}")
                    .format(role, sql.Literal(password)))
        cur.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role))
        cur.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = '60s'").format(role))

    with open(ENV_PATH, "a", encoding="utf-8") as f:
        f.write(f"READER_USER={READER}\nREADER_PASSWORD={password}\n")
    print(f"SETUP DONE. Read-only user '{READER}' is ready.")


if __name__ == "__main__":
    main()
