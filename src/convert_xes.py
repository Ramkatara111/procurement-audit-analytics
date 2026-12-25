"""Phase 1, step 1: turn the XES (XML) file into a CSV, one row per event."""
import csv
import hashlib
import os
import xml.etree.ElementTree as ET
from pathlib import Path

from src.config import CASE_KEYS, CSV_COLUMNS, EVENT_KEYS


def check_md5(path: Path, expected: str) -> None:
    """Stop if the file is not exactly the one we expect."""
    with open(path, "rb") as f:
        actual = hashlib.file_digest(f, "md5").hexdigest()
    if actual != expected:
        raise ValueError(f"MD5 mismatch: expected {expected}, got {actual}")


def read_attributes(element: ET.Element, allowed: list[str]) -> list[str]:
    """Return the element's values in the order of `allowed`.

    An unknown, repeated or missing attribute is an error, so we never lose
    data silently.
    """
    values = {}
    for child in element:
        if child.tag == "event":
            continue
        key = child.get("key")
        if key not in allowed:
            raise ValueError(f"Unknown attribute in <{element.tag}>: {key!r}")
        if key in values:
            raise ValueError(f"Repeated attribute in <{element.tag}>: {key!r}")
        values[key] = child.get("value")
    missing = [k for k in allowed if k not in values]
    if missing:
        raise ValueError(f"Missing attributes in <{element.tag}>: {missing}")
    return [values[k] for k in allowed]


def convert(xes_path: Path, csv_path: Path, limit: int | None = None) -> tuple[int, int]:
    """Stream XES to CSV. Returns (order items, events) written.

    limit: stop after this many order items (used for a quick test).
    """
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temporary name first. If we crash, no half-finished CSV is
    # left behind under the real name.
    tmp_path = csv_path.with_suffix(".tmp")
    items = events = 0

    with open(xes_path, "rb") as source, \
            open(tmp_path, "w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(CSV_COLUMNS)

        parser = ET.iterparse(source, events=("start", "end"))
        _, root = next(parser)  # the outer <log> element

        for when, element in parser:
            if when != "end" or element.tag != "trace":
                continue
            case_values = read_attributes(element, CASE_KEYS)
            for index, event in enumerate(element.iterfind("event"), start=1):
                writer.writerow(
                    case_values + [index] + read_attributes(event, EVENT_KEYS))
                events += 1
            items += 1
            root.clear()  # forget this order item, so memory stays small
            if items == limit:
                break

    os.replace(tmp_path, csv_path)
    return items, events
