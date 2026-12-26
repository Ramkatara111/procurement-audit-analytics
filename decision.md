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

## Phase 2

### 11. Reject the whole order item, not only the bad event
- **Options:** remove only the bad events; reject the whole item; correct the dates.
- **Chose:** reject the whole order item.
- **Why:** an item with a missing event gives wrong answers later. Without its goods receipt, for example, it would look like it was paid before delivery. We cannot know the true date, so we do not correct it.
- **Downside:** some good events are rejected together with the bad one. They stay in `rejected_events`.

### 12. Keep rejected rows in a table, with a reason
- **Options:** delete them; keep a flag column in one table; use a separate table.
- **Chose:** a separate `rejected_events` table with the original text and a reason.
- **Why:** an auditor can ask what was removed and why. Later queries also cannot include bad rows by accident.
- **Downside:** two tables must always add up to the raw table, so we check that on every run.

### 13. Store time as `TIMESTAMP` in UTC
- **Options:** `TIMESTAMPTZ`; `TIMESTAMP` with UTC in the column name.
- **Chose:** `TIMESTAMP`, named `event_time_utc`.
- **Why:** `TIMESTAMPTZ` is shown in each user's own time zone, so the same row could show another date on another PC. This type always shows the value in the file.
- **Downside:** the database does not know that it is UTC. Only the column name says so.

### 14. Money as `NUMERIC`, ids as text
- **Options for money:** `FLOAT` or `NUMERIC`. **For ids:** numbers or text.
- **Chose:** `NUMERIC` for money, text for ids.
- **Why:** `FLOAT` can add tiny rounding errors. An id like `00001` would lose its zeros as a number, and nobody does maths on ids.
- **Downside:** `NUMERIC` is slower than `FLOAT`. That does not matter at this size.

### 15. Drop `org:resource`, keep `User`
- **Options:** keep both; keep one.
- **Chose:** keep one, as `user_id`.
- **Why:** they are identical on every row. Every run checks this, and stops if it is no longer true.
- **Downside:** none for this file. `raw_events` still has both.

### 16. Leave empty spend details empty
- **Options:** fill with "Unknown"; reject the items; leave `NULL`.
- **Chose:** leave `NULL`.
- **Why:** it is the honest value. The items are still valid for the audit rules.
- **Downside:** reports must handle `NULL`, or those items can disappear from a chart.

## Phase 3

### 17. Star schema with one row per order item
- **Options:** query the events directly; one wide table; a star schema.
- **Chose:** a star schema with `fact_po_item` in the middle.
- **Why:** the audit rules are about order items, not events. One row per item makes each rule a simple `WHERE`.
- **Downside:** details of repeated events are lost here. They are still in `clean_events`.

### 18. Status with one `CASE`
- **Options:** several `UPDATE` statements; one `CASE`.
- **Chose:** one `CASE`, in the order out_of_scope, open, simple, complex.
- **Why:** it stops at the first match, so each item gets exactly one status.
- **Downside:** an item that fits two statuses shows only the first.

### 19. Keep deleted orders in `open`
- **Options:** add a `deleted` status; follow the four statuses as planned.
- **Chose:** the four planned statuses.
- **Why:** they stay simple, and the audit rules only use `simple` items anyway.
- **Downside:** 8,132 of the 52,814 open items have a delete event, so "open" must be explained in any report.

### 20. Join vendors by id, never by name
- **Options:** use the vendor name as key; use the vendor id.
- **Chose:** the vendor id.
- **Why:** there are 1,961 ids but only 1,886 names. 49 names belong to more than one id.
- **Downside:** a chart by vendor name can mix two vendors, so charts must also use the id.

### 21. Foreign keys and `CHECK` rules in the database
- **Options:** check only in Python; let the database enforce rules.
- **Chose:** both.
- **Why:** a new item category or unknown user type stops the build and cannot get a wrong status silently.
- **Downside:** loading is a little slower.

### 22. Only the order date is linked to `dim_date`
- **Options:** link every date; link one main date.
- **Chose:** the order date.
- **Why:** Power BI uses one active link between two tables, and the order date exists for every item.
- **Downside:** charts by payment date would need an extra link.

## Phase 4

### 23. Claude wrote the audit SQL
- **Options:** I write the three rules myself, as first planned; Claude writes them.
- **Chose:** Claude wrote them, at my request, and I study them.
- **Why:** to finish the project first.
- **Downside:** I must practise until I can write and explain each rule without help.

### 24. One findings table instead of three flag columns
- **Options:** three true/false columns in the fact table; one table with a row per finding.
- **Chose:** `audit_findings`.
- **Why:** a new rule needs only a new SQL file. Charts by rule are simple.
- **Downside:** items must be counted with `DISTINCT`, because one item can have two findings.

### 25. Power BI project files (PBIP) instead of one `.pbix`
- **Options:** `.pbix`; PBIP text files.
- **Chose:** PBIP.
- **Why:** git can show what changed, and no data is saved in the repository.
- **Downside:** it needs a recent Power BI Desktop, and each person must refresh the data once.

## Phase 5

### 26. Google Gemini Flash-Lite as the one LLM
- **Options:** Claude Opus 5.6 (first choice, paid); Gemini Flash-Lite (free); Groq (free); a local model.
- **Chose:** `gemini-3.5-flash-lite`, with the reply forced into fixed fields. The code was first written for Claude and never run with it.
- **Why:** I wanted a free key, and the free limit is enough for the 50-question test. Only `src/llm.py` had to change, because all LLM code is in that file.
- **Downside:** a smaller model, a limit per minute and per day, and Google may use free-tier data. That is fine for public, anonymised data, but not for a real client.

### 27. Send column names and definitions, never rows
- **Options:** send sample rows; send only the structure.
- **Chose:** only the structure and definitions.
- **Why:** a real company would not want its data sent out. (The Phase 6 note does send the facts of one flagged item.)
- **Downside:** the LLM cannot see typical values unless they are in the definitions.

### 28. Safety in the database first, in Python second
- **Options:** only check the SQL text; only use database rights; both.
- **Chose:** both.
- **Why:** text checks can be tricked. Database rights cannot be passed by clever SQL.
- **Downside:** one more user and password to manage.

### 29. Compare results, not SQL text
- **Options:** compare SQL; compare results.
- **Chose:** results. Row order, column order and extra columns are ignored, and numbers are compared to 1 decimal.
- **Why:** many different queries give the same correct answer.
- **Downside:** a wrong query could give the right number by luck.

## Phase 6

### 30. Block a note that fails the check
- **Options:** show it with a warning; correct it automatically; block it.
- **Chose:** one retry, then block it.
- **Why:** an auditor may copy the text and miss a warning.
- **Downside:** sometimes a harmless note is blocked, for example for writing "two".

## Online version

### 31. Neon and Streamlit Community Cloud
- **Options:** run the app only on my PC; put the whole project on a cloud server; free hosting for the app and a small online database.
- **Chose:** the app on Streamlit Community Cloud and only the six tables it needs (about 88 MB) on Neon, which is PostgreSQL.
- **Why:** both are free, and the same SQL works because it is still PostgreSQL. The app logs in online as the read-only user, never as the owner.
- **Downside:** the database sleeps when nobody uses it, so the first visit is slow. The online data changes only when I run `scripts/deploy_db.py` again. All visitors share one free Gemini limit.

## Audit upgrade

### 32. The date on the vendor's invoice for rule 4
- **Options:** the day we received the invoice; the date on the vendor's invoice.
- **Chose:** the date on the vendor's invoice.
- **Why:** it shows when the vendor already asked for money. By the day of receipt, no order in the data was late, so that rule would find nothing.
- **Downside:** the vendor writes this date, so it can be wrong. Earlier we rejected items because of impossible vendor dates.

### 33. A simple point score to rank the findings
- **Options:** no ranking; points for each rule; machine learning.
- **Chose:** points, all in one SQL file.
- **Why:** 12,163 items are too many to check. Everybody can see why an item is at the top. Machine learning needs known bad orders, and the data has none.
- **Downside:** the points are my own judgement. A real audit team should set them.

### 34. Made-up orders for the automatic tests
- **Options:** upload the real data; skip the tests that need a database; make small, made-up data.
- **Chose:** 5,000 made-up orders that go through the real cleaning, model and audit code.
- **Why:** the real file is 728 MB and stays on my PC. With made-up data, the database and safety tests also run on GitHub.
- **Downside:** one test needs the real file, so it is skipped there. The real totals, such as 251,734 order items, are only checked by `run.py` on my PC.

### 35. dbt for the cleaning and the star schema
- **Options:** keep the SQL files started by Python; move only phases 2 and 3 to dbt; move everything.
- **Chose:** phases 2 and 3. Loading stays in Python, because dbt does not load data. The audit rules stay plain SQL files, because they are short and easy to show to an auditor.
- **Why:** dbt finds the order of the tables itself, and the tests sit next to the tables. It is also a common tool in data engineering jobs.
- **Downside:** more packages, and a test run is slower, because dbt takes a few seconds to start.

### 36. dbt builds in a separate schema first
- **Options:** let dbt replace the real tables directly; build in `public_dbt`, test, then move the tables.
- **Chose:** build, test, then move everything in one transaction.
- **Why:** dbt replaces tables one by one. A failed test could leave new and old tables mixed, and an auditor could draw wrong conclusions.
- **Downside:** needs about 600 MB of extra disk space during a run. The new tables get their read-only rights again in phase 4, so the local app cannot read them for a few seconds.

### 37. Tests instead of database constraints
- **Options:** keep primary keys, foreign keys and checks in PostgreSQL; use dbt tests and unique indexes.
- **Chose:** dbt tests and unique indexes.
- **Why:** the tables are only written by this pipeline, and every run tests them before they are used.
- **Downside:** PostgreSQL itself no longer stops a wrong row that somebody adds by hand.
