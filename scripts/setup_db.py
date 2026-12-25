"""One-time setup: create the project's own database and database user.

You type the 'postgres' admin password here. It is used once and never saved.
The new user gets a random password, which is written to .env (not in git).
"""
import secrets
import tkinter as tk
from pathlib import Path
from tkinter import simpledialog

import psycopg
from psycopg import sql

HOST, PORT = "localhost", 5432
DB_NAME, DB_USER = "procurement_audit", "procurement_app"
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def ask_password() -> str:
    """Small window that shows * for each key, so you can see that typing works."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    password = simpledialog.askstring(
        "PostgreSQL setup", "Password for user 'postgres':", show="*", parent=root)
    root.destroy()
    if password is None:
        raise SystemExit("Cancelled. Nothing changed.")
    return password


def main() -> None:
    if ENV_PATH.exists():
        raise SystemExit(".env already exists, so setup was already done. Nothing changed.")

    print("PostgreSQL setup. Type the password in the small window that opens.", flush=True)
    for attempt in range(3):
        try:
            conn = psycopg.connect(
                host=HOST, port=PORT, dbname="postgres", user="postgres",
                password=ask_password(),
                autocommit=True)  # CREATE DATABASE cannot run in a transaction
            break
        except psycopg.OperationalError:
            print("Could not log in. Check the password and try again.", flush=True)
    else:
        raise SystemExit("Setup stopped after 3 tries. Nothing changed.")

    app_password = secrets.token_urlsafe(24)
    with conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (DB_USER,))
        action = "ALTER" if cur.fetchone() else "CREATE"
        cur.execute(sql.SQL(action + " ROLE {} LOGIN PASSWORD {}").format(
            sql.Identifier(DB_USER), sql.Literal(app_password)))

        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,))
        if not cur.fetchone():
            cur.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0")
                        .format(sql.Identifier(DB_NAME), sql.Identifier(DB_USER)))

    ENV_PATH.write_text(
        f"DB_HOST={HOST}\nDB_PORT={PORT}\nDB_NAME={DB_NAME}\n"
        f"DB_USER={DB_USER}\nDB_PASSWORD={app_password}\n", encoding="utf-8")
    print(f"SETUP DONE. Database '{DB_NAME}' and user '{DB_USER}' are ready.")


if __name__ == "__main__":
    main()
