"""Run the whole pipeline with one command.

    .venv\\Scripts\\python.exe run.py                 full run
    .venv\\Scripts\\python.exe run.py --sample 1000   convert only 1,000 order items, no load
"""
import argparse
import time

from src import config
from src.convert_xes import check_md5, convert
from src.load_raw import load


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, metavar="N",
                        help="convert only the first N order items and stop")
    args = parser.parse_args()
    start = time.time()

    def log(message: str) -> None:
        print(f"[{time.time() - start:6.1f}s] {message}", flush=True)

    log("Phase 1: checking MD5")
    check_md5(config.XES_PATH, config.EXPECTED_MD5)
    log("PASS  MD5 matches")

    if args.sample:
        items, events = convert(config.XES_PATH, config.SAMPLE_CSV_PATH, args.sample)
        log(f"Sample: {items:,} order items, {events:,} events -> {config.SAMPLE_CSV_PATH.name}")
        return

    # Connect before the long conversion, so a wrong password fails early.
    with config.connect() as conn:
        log("Converting XES to CSV")
        items, events = convert(config.XES_PATH, config.CSV_PATH)
        log(f"Wrote {items:,} order items, {events:,} events -> {config.CSV_PATH.name}")

        log("Loading raw_events")
        load(conn, config.CSV_PATH, config.EXPECTED_ITEMS, config.EXPECTED_EVENTS)
    log("Phase 1 done")


if __name__ == "__main__":
    main()
