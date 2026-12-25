# Plan

Status: `todo`, `in progress`, `done`. Work stops after each phase until I say "next".

| Phase | Status |
|---|---|
| 1. Convert and load | done |
| 2. Clean | done |
| 3. Model | done |
| 4. Audit rules and dashboard | todo |
| 5. Ask in English | todo |
| 6. AI audit note | todo |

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
I write this SQL. Claude gives the task and hints, then reviews.
- [ ] Paid before goods arrived (compare dates, not times)
- [ ] Price changed after ordering
- [ ] Same person ordered and received (ignore batch users and "NONE")
- [ ] 2-page Power BI dashboard
- [ ] `run.py` runs phases 1 to 4
- [ ] Tests, docs, commit

## Phase 5: Ask in English
- [ ] Question -> SQL -> answer, always showing the SQL
- [ ] Metric definitions in one file
- [ ] Read-only database user, SELECT only, approved tables, row limit, timeout
- [ ] "I can't answer that" when data is missing
- [ ] 25 questions with known answers: real accuracy with and without the definitions
- [ ] Tests, docs, commit

## Phase 6: AI audit note
- [ ] LLM explains orders already flagged by SQL, using only the given facts
- [ ] Check every date and number against the database
- [ ] Tests, docs, commit
