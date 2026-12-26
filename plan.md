# Plan

Status: `todo`, `in progress`, `done`. On 2026-12-26 I asked for phases 4 to 6 to be built without stopping.

| Phase | Status |
|---|---|
| 1. Convert and load | done |
| 2. Clean | done |
| 3. Model | done |
| 4. Audit rules and dashboard | done |
| 5. Ask in English | done |
| 6. AI audit note | done |
| Online version | done |
| Audit upgrade | done |
| Automatic tests | done |
| dbt | done |

## Phase 1: Convert and load
- [x] Check the MD5
- [x] Inspect the file: date format and time zone
- [x] XES to CSV converter, streaming, one row per event
- [x] Test on 1,000 order items (15,351 events)
- [x] Convert the full file (67 seconds, 42 MB peak memory, 446 MB CSV)
- [x] Load into `raw_events` in chunks
- [x] Run twice without duplicates
- [x] Pass/fail against expected counts
- [x] Tests pass, docs updated, commit

## Phase 2: Clean
- [x] Fix types (dates, numbers, true/false)
- [x] Move order items with any event before 2018 or in 2020 to a rejected table, with a reason
- [x] Clean + rejected = all order items
- [x] Tests, docs, commit

## Phase 3: Model
- [x] `fact_po_item` (one row per order item), `dim_vendor`, `dim_user`, `dim_date`
- [x] Give each item the first status that fits:
  1. `out_of_scope`: 2-way match or consignment
  2. `open`: no "Clear Invoice" event
  3. `simple`: exactly one each of "Create Purchase Order Item", "Record Goods Receipt", "Record Invoice Receipt", "Clear Invoice", and no cancel events
  4. `complex`: everything else
- [x] Status counts + rejected = all order items
- [x] Tests, docs, commit

## Phase 4: Audit rules and dashboard (simple orders only)
- [x] Paid before goods arrived (compare dates, not times): 14
- [x] Price changed after ordering: 7,639
- [x] Same person ordered and received (ignore batch users and "NONE"): 2,372
- [x] `run.py` runs phases 1 to 4
- [x] 2-page Power BI dashboard built as project files
- [x] Open the dashboard in Power BI Desktop, load the data and check both pages against the database
- [x] Look once more after the style changes (darker titles, wider table)

## Phase 5: Ask in English
- [x] Question -> SQL -> answer, always showing the SQL
- [x] Metric definitions in one file: `config/metrics.md`
- [x] Read-only database user, SELECT only, approved tables, row limit, timeout
- [x] "I can't answer that" when data is missing
- [x] 25 questions with known answers
- [x] Real accuracy (Gemini, 2026-12-26): 25 of 25 with the definitions, 18 of 25 without

## Phase 6: AI audit note
- [x] LLM explains orders already flagged by SQL, using only the given facts
- [x] Check every date and number against the database
- [x] Tried with the real LLM on 9 flagged items, 3 per rule: all 9 notes passed the check

## Online version
- [x] Script that copies the five tables online, tested twice on a temporary PostgreSQL server
- [x] App tested in a clean copy with only the online settings
- [x] Copy the tables to Neon
- [x] Start the app on Streamlit Community Cloud and check it: https://procurement-audit.streamlit.app/

## Audit upgrade
- [x] Rule 4, ordered after the invoice: 2,381
- [x] Ranked list of what to check first: 137 high, 4,499 medium, 7,527 low
- [x] "Check first" tab in the app
- [x] "Check first" page in the dashboard files
- [x] Open the new page in Power BI, check it and take new screenshots
- [x] Copy the new tables to Neon, then push, then check the live app
- [x] Measure the accuracy again with rule 4 in the data: again 25 of 25 with the definitions, 18 of 25 without
- [x] Wrong answer on the live app (5,081, not 2,372): definitions made clearer, then 3 runs with them: 25, 25 and 25 of 25

## Automatic tests (GitHub Actions)
- [x] Script that makes 5,000 made-up orders, because the real data is too big for GitHub
- [x] Workflow that runs the tests on every push
- [x] First real run on GitHub passed
- [x] Badge in the README

## dbt
- [x] Cleaning and star schema as dbt models, with 54 dbt tests
- [x] Full data: all 6 tables have exactly the same rows and columns as before
- [x] `run.py`, the tests and GitHub Actions use dbt
- [x] Merged into `main` and run on the real tables: all 8 tables, with the audit results, are identical
