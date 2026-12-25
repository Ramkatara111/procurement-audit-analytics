# How it works

## Phase 1: Convert and load

```
BPI_Challenge_2019.xes -> check MD5 -> stream to CSV -> COPY into raw_events -> check counts
```

**The data.** One `<trace>` is one order item: a line on a purchase order. Each
`<event>` inside it is something that happened to that item, such as "Record
Goods Receipt", with a time and a user.

**The shape.** We make one row per event and repeat the order item's details on
each row. Item columns start with `case`, event columns with `event`.

| File | What it does |
|---|---|
| `run.py` | Runs everything in order |
| `src/config.py` | Paths, expected counts, column names, database connection |
| `src/convert_xes.py` | MD5 check, and XES to CSV |
| `src/load_raw.py` | CSV to PostgreSQL, and the PASS/FAIL checks |
| `sql/01_raw_events.sql` | The raw table |
| `scripts/setup_db.py` | One time: creates the database, user and `.env` |

**Streaming.** `iterparse` reads the XML bit by bit and tells us when a
`<trace>` is complete. We write its rows, then `root.clear()` forgets it. The
full 728 MB file took 67 seconds and used at most 42 MB of memory.

**Safe to run twice.** Emptying the table, loading and checking counts are one
transaction. Either all of it happens or none of it. The primary key (order item
id + event index) also makes the database refuse duplicates.

### Real output of the full run
```
[   0.0s] Phase 1: checking MD5
[   1.2s] PASS  MD5 matches
[   1.3s] Converting XES to CSV
[  89.1s] Wrote 251,734 order items, 1,595,923 events -> raw_events.csv
[  89.1s] Loading raw_events
  PASS  order items: 251,734 (expected 251,734)
  PASS  events: 1,595,923 (expected 1,595,923)
[ 138.2s] Phase 1 done
```
A second load gave the same row count and the same fingerprint (a hash of all
rows), so nothing was duplicated or changed. The table uses 546 MB.

### What the real file showed
| Check | Result |
|---|---|
| Order items / events | 251,734 / 1,595,923 |
| Date format | `2018-01-02T12:53:00.000Z`, the same on every event |
| Time precision | Minutes: seconds are always 00 |
| Time zone | `Z` = UTC |
| Item ids | Unique |
| `User` and `org:resource` | Identical on every row |
| Empty values | 16,294 event rows have no spend classification, area or sub area |
| Order items with an event before 2018 or in 2020 | 266 |

**How do we know the time is really UTC?** "Vendor creates invoice" is always at
22:59 in winter and 21:59 in summer. That is 23:59 in Central Europe all year,
so the times were correctly converted from local time to UTC.

**Why it matters.** Between 22:00 and midnight UTC it can already be the next
day in Central Europe. This changes the calendar date of 64,077 events (4%),
including 2,401 goods receipts and 0 "Clear Invoice" events. We keep UTC, and
state this limit when a rule compares dates.

### Interview questions

**Why not load the whole XML file?**
"An XML tree in memory is several times bigger than the file, and this file is
728 megabytes. I read one order item at a time and clear it, so memory stayed at
about 42 megabytes."

**Why not use pm4py?**
"It would work, but I wanted to control memory and understand each step. The
converter is short and uses only Python's standard library."

**How do you know you did not lose data?**
"I check the MD5 of the source, I counted the tags with a separate text search,
and I compare the final counts with the expected ones. The converter also stops
if it sees an attribute it does not know."

**What happens if you run the pipeline twice?**
"The table is replaced, not added to. Truncate, load and checks are in one
transaction, so if something fails the old data is still there. A primary key
also blocks duplicates."

**Why is everything text in the raw table?**
"The raw layer should be a true copy of the source. If I find a cleaning mistake
later, I can fix it without reading the source again. It also avoids time zone
shifts, because PostgreSQL shows time-zone dates in the session's zone."

**Why COPY and not INSERT?**
"COPY sends the data as one stream, so it avoids the work of handling 1.6 million
separate statements. I send it in 4 megabyte chunks, so memory stays low."

**What is a limitation of this phase?**
"It is a full reload. That is fine for one fixed file, but for daily data I would
load only new or changed rows."
