# Decisions

Each entry: the options, what we chose, why, and the downside.

## Phase 1

### 1. Read the XES with `iterparse`
- **Options:** load the whole XML; pm4py; stream with Python's built-in `iterparse`.
- **Chose:** `iterparse`, clearing each order item after writing it.
- **Why:** memory stays small whatever the file size. No extra library, and every line can be explained.
- **Downside:** more code than one pm4py call, and it reads the file on one CPU core.

### 2. Stop on anything unexpected
- **Options:** skip unknown or missing attributes; log them; stop.
- **Chose:** stop with an error.
- **Why:** audit data must not disappear silently.
- **Downside:** a new version of the file with one extra field would need a code change.

### 3. CSV as a step between XES and PostgreSQL
- **Options:** insert directly from the XML; write a CSV first.
- **Chose:** CSV first, then `COPY`.
- **Why:** the CSV can be opened and checked, and `COPY` is much faster than row-by-row inserts.
- **Downside:** extra disk space, because order item details repeat on every event row.

### 4. Raw table keeps source values as text
- **Options:** convert types while loading; load as text and convert later.
- **Chose:** text now, types in Phase 2.
- **Why:** the raw table stays a true copy of the source. Text dates cannot be shifted by a time zone setting.
- **Downside:** bigger table, and it cannot be used for date or number maths directly.

### 5. Added one column: `event index`
- **Options:** use only the timestamp for order; add the position inside the order item.
- **Chose:** add it (1, 2, 3...). It is the only column that is not from the source.
- **Why:** events of one item often share the same minute, so time cannot give the order or identify a row. With the item id it makes a primary key.
- **Downside:** it is the order in the file, which does not prove which event really happened first.

### 6. Safe to run twice: replace everything in one transaction
- **Options:** append and remove duplicates; insert only new rows; empty and reload.
- **Chose:** `TRUNCATE`, `COPY`, check counts, then commit. A failed check undoes everything.
- **Why:** simple, and the source is one fixed file. The primary key is a second protection against duplicates.
- **Downside:** reloads everything each time. A daily feed of new data would need incremental loading.

### 7. Load in 4 MB chunks with `COPY`
- **Options:** `INSERT` per row; batches of inserts; `COPY` in chunks.
- **Chose:** `COPY`, sending 4 MB of the file at a time.
- **Why:** fast, and Python never holds the full CSV in memory.
- **Downside:** one bad row stops the whole load. We accept that because partial data is worse.

### 8. Column names
- **Options:** keep the CSV names with spaces; use snake_case in PostgreSQL.
- **Chose:** CSV keeps `case Item Category`; PostgreSQL uses `case_item_category`.
- **Why:** names with spaces need double quotes in every SQL query.
- **Downside:** two spellings. One small function (`db_column`) does the change.

### 9. Separate database user
- **Options:** use the `postgres` admin; create a project user.
- **Chose:** `procurement_app`, which owns only this database. Its random password is in `.env`.
- **Why:** a mistake in this project cannot touch other databases as admin.
- **Downside:** one extra setup step. Phase 5 needs another, read-only user.

### 10. Keep times in UTC, as in the file
- **Options:** convert to Central European time; keep UTC.
- **Chose:** keep UTC, with no shifting.
- **Why:** it is what the source says, and the data supports it: "Vendor creates invoice" is at 22:59 in winter and 21:59 in summer, which is always 23:59 in Central Europe.
- **Downside:** 64,077 events (4%) fall on a different calendar date in Central Europe, including 2,401 goods receipts and 0 "Clear Invoice" events. Phase 4 rules that compare dates must mention this.
