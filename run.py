"""Run the whole pipeline with one command.

    .venv\\Scripts\\python.exe run.py                  full run
    .venv\\Scripts\\python.exe run.py --from-phase 3   start at phase 3, reuse earlier results
    .venv\\Scripts\\python.exe run.py --sample 1000    convert only 1,000 order items, no load
"""
import argparse
import time

from src import config
from src.audit import run_audit
from src.clean import clean
from src.convert_xes import check_md5, convert
from src.load_raw import load
from src.model import build_model

START = time.time()


def log(message: str) -> None:
    print(f"[{time.time() - START:6.1f}s] {message}", flush=True)


def phase_1(conn) -> None:
    log("Phase 1: checking MD5")
    check_md5(config.XES_PATH, config.EXPECTED_MD5)
    log("PASS  MD5 matches")
    log("Converting XES to CSV")
    items, events = convert(config.XES_PATH, config.CSV_PATH)
    log(f"Wrote {items:,} order items, {events:,} events -> {config.CSV_PATH.name}")
    log("Loading raw_events")
    load(conn, config.CSV_PATH, config.EXPECTED_ITEMS, config.EXPECTED_EVENTS)
    log("Phase 1 done")


def phase_2(conn) -> None:
    log("Phase 2: cleaning")
    clean(conn)
    log("Phase 2 done")


def phase_3(conn) -> None:
    log("Phase 3: building the model")
    build_model(conn)
    log("Phase 3 done")


def phase_4(conn) -> None:
    log("Phase 4: audit rules")
    todo = run_audit(conn)
    log(f"Phase 4 not finished: {len(todo)} rules to write" if todo else "Phase 4 done")


PHASES = {1: phase_1, 2: phase_2, 3: phase_3, 4: phase_4}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, metavar="N",
                        help="convert only the first N order items and stop")
    parser.add_argument("--from-phase", type=int, choices=PHASES, default=1,
                        help="start at this phase, using the results of earlier ones")
    args = parser.parse_args()

    if args.sample:
        check_md5(config.XES_PATH, config.EXPECTED_MD5)
        items, events = convert(config.XES_PATH, config.SAMPLE_CSV_PATH, args.sample)
        log(f"Sample: {items:,} order items, {events:,} events -> {config.SAMPLE_CSV_PATH.name}")
        return

    # Connect first, so a wrong password fails before the long conversion.
    with config.connect() as conn:
        for number, phase in PHASES.items():
            if number >= args.from_phase:
                phase(conn)
                conn.commit()


if __name__ == "__main__":
    main()
