"""Copy the tables the app needs to an online PostgreSQL database (Neon).

You paste the online database's connection string in a small window. It is never saved.
The raw data stays on this PC. Running it again replaces the online tables.
"""
import os
import secrets
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import simpledialog

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import APPROVED_TABLES, ROOT, SQL_DIR, connect  # noqa: E402

PG_BIN = Path(r"C:\Program Files\PostgreSQL\18\bin")
READER = "procurement_reader"
SECRETS_PATH = ROOT / "data" / "online_secrets.toml"  # data/ is not in git


def ask_url() -> str:
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    url = simpledialog.askstring("Online database", "Paste the Neon connection string:",
                                 show="*", parent=root)
    root.destroy()
    if not url:
        raise SystemExit("Cancelled. Nothing changed.")
    return url.strip()


def pg_env(host, port, dbname, user, password, sslmode="prefer") -> dict:
    """Login for pg_dump and psql. Not on the command line, where other programs could see it."""
    return {**os.environ, "PGHOST": host, "PGPORT": str(port), "PGDATABASE": dbname,
            "PGUSER": user, "PGPASSWORD": password, "PGSSLMODE": sslmode}


def copy_tables(source: dict, target: dict) -> None:
    """pg_dump reads the local tables, psql writes them online in one transaction."""
    dump_file = ROOT / "data" / "online_tables.sql"
    tables = [arg for t in APPROVED_TABLES for arg in ("-t", f"public.{t}")]
    try:
        subprocess.run([PG_BIN / "pg_dump", "--no-owner", "--no-acl", "--clean", "--if-exists",
                        *tables, "-f", dump_file], env=source, check=True)
        subprocess.run([PG_BIN / "psql", "-X", "-q", "-1", "-v", "ON_ERROR_STOP=1",
                        "-o", os.devnull, "-f", dump_file], env=target, check=True)
    finally:
        dump_file.unlink(missing_ok=True)


def create_reader(conn: psycopg.Connection) -> str | None:
    """Create the read-only user online. Returns its new password, or None if it already exists."""
    password = None
    role = sql.Identifier(READER)
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (READER,)).fetchone():
        password = secrets.token_urlsafe(24)
        conn.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(password)))
    conn.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role))
    conn.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = '60s'").format(role))
    conn.execute((SQL_DIR / "05_reader_grants.sql").read_text(encoding="utf-8"))
    return password


def count_rows(conn: psycopg.Connection) -> dict:
    return {t: conn.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))).fetchone()[0]
            for t in APPROVED_TABLES}


def main() -> None:
    print("Paste the connection string in the small window that opens.", flush=True)
    try:
        url = conninfo_to_dict(ask_url())
        host, dbname, user, password = (url[k] for k in ("host", "dbname", "user", "password"))
    except (psycopg.ProgrammingError, KeyError):
        raise SystemExit("That is not a full connection string (postgresql://user:password@host/db).")
    port = url.get("port") or 5432
    is_local = host in ("localhost", "127.0.0.1")
    if is_local and str(port) == "5432":
        raise SystemExit("That is the database on this PC. Paste the online one.")
    # Online, the connection must be encrypted.
    login = dict(host=host, port=port, dbname=dbname, sslmode="prefer" if is_local else "require")

    with connect() as local:
        expected = count_rows(local)
        i = local.info
        source = pg_env(i.host, i.port, i.dbname, i.user, i.password)

    try:
        psycopg.connect(user=user, password=password, connect_timeout=20, **login).close()
        print("Connected. Copying the tables, this can take a few minutes...", flush=True)
        copy_tables(source, pg_env(user=user, password=password, **login))
        with psycopg.connect(user=user, password=password, connect_timeout=20, **login) as conn:
            reader_password = create_reader(conn)
            found = count_rows(conn)
            can_read = {t: conn.execute("SELECT has_table_privilege(%s, %s, 'SELECT')",
                                        (READER, t)).fetchone()[0] for t in APPROVED_TABLES}
    except psycopg.Error as error:
        raise SystemExit(f"Database error: {error}")
    except subprocess.CalledProcessError:
        raise SystemExit("Copying failed, see the message above. The online tables were not changed.")

    for table in APPROVED_TABLES:
        result = "PASS" if found[table] == expected[table] and can_read[table] else "FAIL"
        print(f"  {result}  {table}: {found[table]:,} (expected {expected[table]:,})")
    if found != expected or not all(can_read.values()):
        raise SystemExit("The online data is not complete, or the app cannot read it.")
    if reader_password is None:
        print("UPLOAD DONE. The app keeps its old settings, so there is nothing else to change.")
        return

    values = {"DB_HOST": host, "DB_PORT": str(port), "DB_NAME": dbname, "DB_SSLMODE": login["sslmode"],
              "READER_USER": READER, "READER_PASSWORD": reader_password,
              "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY", "")}
    SECRETS_PATH.write_text("".join(f'{k} = "{v}"\n' for k, v in values.items()), encoding="utf-8")
    print("UPLOAD DONE. The settings for the online app are in data\\online_secrets.toml.")


if __name__ == "__main__":
    main()
