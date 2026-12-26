"""Fill an EMPTY database with 5,000 made-up orders, for the automatic tests on GitHub.

The real data is too big for GitHub. These orders go through the same cleaning, model
and audit code as the real ones. The script stops if the database already has data.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.audit import run_audit  # noqa: E402
from src.clean import clean  # noqa: E402
from src.config import CSV_COLUMNS, SQL_DIR, connect, db_column  # noqa: E402
from src.model import build_model  # noqa: E402

ORDERS = 5_000
COLUMNS = [db_column(c) for c in CSV_COLUMNS]


def make_order(n: int) -> list[dict]:
    """One order item. The remainder of n decides what is special about it."""
    ordered = datetime(2018, 2, 1, 10) + timedelta(days=n % 330)
    orderer = "batch_00" if n % 40 == 0 else f"user_{n % 30:03}"
    receiver = orderer if n % 15 == 0 else "user_100"

    def day(days: int) -> datetime:
        return ordered + timedelta(days=days)

    events = [
        (ordered, "Create Purchase Order Item", orderer),
        (day(-10 if n % 20 == 0 else 3), "Vendor creates invoice", "NONE"),
        (day(5), "Record Goods Receipt", receiver),
        (day(7), "Record Invoice Receipt", "user_101"),
    ]
    if n % 7:                                   # the others are still open
        events.append((day(2 if n % 50 == 0 else 20), "Clear Invoice", "user_102"))
    if n % 10 == 0:
        events.append((day(1), "Change Price", "user_103"))
    if n % 25 == 1:
        events.append((day(6), "Cancel Goods Receipt", "user_100"))
    if n == 1:                                  # must be rejected
        events.append((datetime(2017, 1, 1), "Vendor creates invoice", "NONE"))

    item = {c: "x" for c in COLUMNS} | {
        "case_concept_name": f"{n:010}_00010", "case_purchasing_document": f"{n // 2:010}",
        "case_item": "00010", "case_vendor": f"vendorID_{n % 60:04}",
        "case_company": f"companyID_{n % 3:04}",
        "case_item_category": "Consignment" if n % 13 == 0 else "3-way match, invoice before GR",
        "case_gr_based_inv_verif": "false", "case_goods_receipt": "true",
        "event_cumulative_net_worth_eur": str(n % 997),
    }
    return [item | {
        "event_index": index, "event_concept_name": activity, "event_user": user,
        "event_org_resource": user, "event_time_timestamp": f"{time:%Y-%m-%dT%H:%M}:00.000Z",
    } for index, (time, activity, user) in enumerate(sorted(events), start=1)]


def main() -> None:
    with connect() as conn:
        conn.autocommit = True
        if conn.execute("SELECT to_regclass('raw_events')").fetchone()[0]:
            raise SystemExit("This database already has raw_events. Nothing changed.")
        with conn.transaction(), conn.cursor() as cur:
            cur.execute((SQL_DIR / "01_raw_events.sql").read_text(encoding="utf-8"))
            with cur.copy(f"COPY raw_events ({', '.join(COLUMNS)}) FROM STDIN") as copy:
                for n in range(1, ORDERS + 1):
                    for event in make_order(n):
                        copy.write_row([event[c] for c in COLUMNS])
        clean(conn)
        build_model(conn)
        run_audit(conn)


if __name__ == "__main__":
    main()
