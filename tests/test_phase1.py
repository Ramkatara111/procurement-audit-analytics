"""Phase 1 tests. The database tests use a temporary schema, never the real table."""
import csv
import re

import psycopg
import pytest

from src import config
from src.convert_xes import check_md5, convert
from src.load_raw import load


def make_trace(item_id: str, activities: list[str], extra: str = "") -> str:
    case = "".join(
        f'<string key="{k}" value="{item_id if k == "concept:name" else "A &amp; é"}"></string>'
        for k in config.CASE_KEYS)
    events = "".join(
        "<event>" + "".join(
            f'<string key="{k}" value="{v}"></string>' for k, v in {
                "User": "NONE", "org:resource": "NONE", "concept:name": a,
                "Cumulative net worth (EUR)": "298.0",
                "time:timestamp": "2018-01-02T22:59:00.000Z"}.items()
        ) + "</event>" for a in activities)
    return f"<trace>{case}{extra}{events}</trace>"


def write_xes(path, *traces):
    path.write_text('<?xml version="1.0" encoding="UTF-8"?><log>'
                    + "".join(traces) + "</log>", encoding="utf-8")
    return path


@pytest.fixture
def small_xes(tmp_path):
    return write_xes(tmp_path / "small.xes",
                     make_trace("1_00001", ["Create", "Clear"]),
                     make_trace("1_00002", ["Create"]))


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------- conversion ----------

def test_one_row_per_event_with_item_details_repeated(small_xes, tmp_path):
    out = tmp_path / "out.csv"
    assert convert(small_xes, out) == (2, 3)
    rows = read_csv(out)
    assert [(r["case concept:name"], r["event index"], r["event concept:name"]) for r in rows] == [
        ("1_00001", "1", "Create"), ("1_00001", "2", "Clear"), ("1_00002", "1", "Create")]


def test_all_columns_are_prefixed(small_xes, tmp_path):
    out = tmp_path / "out.csv"
    convert(small_xes, out)
    assert all(c.startswith(("case ", "event ")) for c in read_csv(out)[0])


def test_text_and_time_are_not_changed(small_xes, tmp_path):
    out = tmp_path / "out.csv"
    convert(small_xes, out)
    row = read_csv(out)[0]
    assert row["case Vendor"] == "A & é"
    assert row["event time:timestamp"] == "2018-01-02T22:59:00.000Z"


def test_limit_stops_early(small_xes, tmp_path):
    assert convert(small_xes, tmp_path / "out.csv", limit=1) == (1, 2)


def test_unknown_attribute_stops_and_leaves_no_csv(tmp_path):
    bad = write_xes(tmp_path / "bad.xes",
                    make_trace("1", ["Create"], '<string key="New" value="x"></string>'))
    with pytest.raises(ValueError, match="Unknown attribute"):
        convert(bad, tmp_path / "out.csv")
    assert not (tmp_path / "out.csv").exists()


def test_wrong_md5_is_rejected(small_xes):
    with pytest.raises(ValueError, match="MD5 mismatch"):
        check_md5(small_xes, config.EXPECTED_MD5)


@pytest.mark.skipif(not config.XES_PATH.exists(), reason="real data file not present")
def test_first_1000_real_items_match_an_independent_count(tmp_path):
    """Count tags with plain text search and compare with the XML parser."""
    items, events = convert(config.XES_PATH, tmp_path / "out.csv", limit=1000)
    with open(config.XES_PATH, "rb") as f:
        text = f.read(40_000_000)
    ends = [m.end() for m in re.finditer(rb"</trace>", text)][:1000]
    assert len(ends) == 1000, "read more bytes"
    assert (items, events) == (1000, text[:ends[-1]].count(b"<event>"))


# ---------- loading ----------

@pytest.fixture
def test_conn():
    if not (config.ROOT / ".env").exists():
        pytest.skip("no .env: run scripts/setup_db.py")
    with config.connect() as conn:
        conn.autocommit = True
        conn.execute("DROP SCHEMA IF EXISTS test_phase1 CASCADE")
        conn.execute("CREATE SCHEMA test_phase1")
        conn.execute("SET search_path TO test_phase1")
        yield conn
        conn.execute("DROP SCHEMA test_phase1 CASCADE")


def count(conn):
    return conn.execute("SELECT count(*) FROM raw_events").fetchone()[0]


def test_loading_twice_makes_no_duplicates(small_xes, tmp_path, test_conn):
    out = tmp_path / "out.csv"
    convert(small_xes, out)
    load(test_conn, out, 2, 3)
    load(test_conn, out, 2, 3)
    assert count(test_conn) == 3


def test_failed_load_keeps_the_old_data(small_xes, tmp_path, test_conn):
    out = tmp_path / "out.csv"
    convert(small_xes, out)
    load(test_conn, out, 2, 3)
    with pytest.raises(ValueError, match="Count check failed"):
        load(test_conn, out, 2, 999)
    assert count(test_conn) == 3


def test_database_refuses_a_duplicate_event(small_xes, tmp_path, test_conn):
    out = tmp_path / "out.csv"
    convert(small_xes, out)
    load(test_conn, out, 2, 3)
    with pytest.raises(psycopg.errors.UniqueViolation):
        test_conn.execute("INSERT INTO raw_events SELECT * FROM raw_events LIMIT 1")
