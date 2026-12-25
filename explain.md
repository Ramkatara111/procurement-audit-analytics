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

### Practice questions I was asked after Phase 1

**1. The file is 728 MB, but the converter used only about 42 MB of memory. How?**
"We used Python's iterparse instead of loading the whole XML file. It reads one
order item at a time, writes its events to the CSV, then clears it from memory.
So only a small part of the file is in memory at any moment."

*Explanation:* it is like reading a book one page at a time instead of
memorising the whole book. The memory needed depends on the biggest order item,
not on the size of the file.

**2. If the load fails halfway through, what is in `raw_events` afterwards?**
"Exactly the data that was there before the load started. I send the data in
chunks to save memory, but it is all one transaction with one commit at the end.
If anything fails, PostgreSQL rolls everything back."

*Explanation:* a **chunk** is how we send data. A **commit** is when it becomes
permanent. They are different things, and we commit only once.

*Common mistake (I made it first):* saying that the chunks already sent stay in
the table. That is only true if the loader commits after every chunk. Ours does not.

**3. Why did we store dates as text in the raw table?**
"To keep the original values without guessing their format. We check and convert
them in the cleaning phase, so a bad date is found and not silently lost. It also
avoids time zone shifts."

*Explanation:* PostgreSQL shows `timestamptz` values in the session's time zone.
In India, 22:59 UTC on 2 January appears as 04:29 on 3 January. That is another
date, and it could break a rule that compares dates.

**4. The load has sent 90 of about 107 chunks and the laptop loses power. What is in `raw_events` after the restart?**
"All the rows from the last successful load, and none of the 90 new chunks. The
commit never happened, so PostgreSQL ignores that unfinished work when it restarts."

*Explanation:* it is like a bank transfer. If the power fails between taking money
from one account and adding it to the other, the bank must save both steps or neither.

**5. Follow-up: when would you commit after every chunk?**
"For a very large load that takes hours, so I can continue from the last chunk.
The cost is that a failure leaves a half-filled table, and I must track my
progress. Our load takes about 48 seconds, so starting again is simpler and safer."

## Phase 2: Clean

```
raw_events -> find bad order items -> rejected_events (original text + reason)
                                   -> clean_events    (correct types)
```

`sql/02_clean.sql` does the work and `src/clean.py` runs it and checks the result.
`raw_events` is only read, never changed.

| Table | Order items | Events |
|---|---|---|
| `raw_events` | 251,734 | 1,595,923 |
| `clean_events` | 251,468 | 1,587,831 |
| `rejected_events` | 266 | 8,092 |

Reasons: 264 items have an event before 2018, and 2 have an event in 2020.

**Type changes**

| Column | From | To |
|---|---|---|
| `event_time_utc` | text | `TIMESTAMP`, still UTC |
| `net_worth_eur` | text | `NUMERIC` |
| `gr_based_invoice`, `goods_receipt_expected` | text | `BOOLEAN` |
| ids such as `item_number` | text | text, so `00001` keeps its zeros |

**The checks on every run.** Clean + rejected = raw, for items and for events. No
clean event is outside 2018-2019. Every clean time and amount is compared with
its original text. If one check fails, everything is undone.

**What the bad dates look like.** There are 320 bad events, and one is as old as
1948. Of these, 311 of the 318 old ones and both 2020 ones are vendor documents
("Vendor creates invoice" or "Vendor creates debit memo"). The other 7 are "Create
Purchase Requisition Item" events. The data does not say why the dates are wrong.

**A limit to know.** The rule rejects 2020 but not late 2019. Seven events between
February and December 2019 pass, although the rest of the data ends in January
2019. They are also vendor documents, which the Phase 4 rules do not use.

### Interview questions

**How did you handle bad data?**
"I rejected 266 order items out of 251,734, about 0.1 percent, because they had an
event before 2018 or in 2020. I moved them to a separate table with the reason, so
nothing is deleted silently."

**Why reject the whole item for one bad event?**
"If I remove one event, the order's story has a gap. For example, an order without
its goods receipt event looks like it was paid before delivery. That would be a
false finding."

**How do you prove the cleaning is correct?**
"Clean plus rejected must equal raw. I also turn every clean time back into text and
compare it with the original, and I compare every amount. Differences must be zero."

**Why not use TIMESTAMPTZ?**
"It shows the time in each user's own time zone. My rules compare dates, so the same
query could give another answer on another PC. I store UTC and say so in the name."

### Practice questions I was asked after Phase 2

**1. Why did we reject the whole order item when only one event had a bad date?**
"Because an order item is a story. If I remove one event, the story has a gap and a
rule could give a false finding. All its rows are kept in `rejected_events`."

**2. How do we prove that cleaning did not lose or change data?**
"Clean plus rejected equals raw, for items and events. Every clean time and amount
is also compared with its original, and the number of differences must be zero."

**3. Why `TIMESTAMP` and not `TIMESTAMPTZ`?**
"`TIMESTAMPTZ` is shown in each user's time zone, so a date could change from one PC
to another. I store UTC, and the column name says so."

## Phase 3: Model

```
              dim_vendor
                  |
dim_date --- fact_po_item --- dim_user
```

This is a **star schema**: one fact table in the middle and small tables around it
that describe who and when. `sql/03_model.sql` builds it, `src/model.py` checks it.

| Table | One row is | Rows |
|---|---|---|
| `fact_po_item` | one order item | 251,468 |
| `dim_vendor` | one vendor | 1,961 |
| `dim_user` | one user: human, batch or none | 627 |
| `dim_date` | one day of 2018 or 2019 | 730 |

**From many events to one row.** `GROUP BY po_item_id` makes one row per item.
`count(*) FILTER (WHERE activity = 'Clear Invoice')` counts only one kind of event.
`min(event_time_utc) FILTER (...)` takes its first time.

**Status.** A `CASE` checks the lines from top to bottom and stops at the first one
that fits.

| Status | Order items | Meaning |
|---|---|---|
| `out_of_scope` | 15,526 | 2-way match or consignment |
| `open` | 52,814 | no "Clear Invoice" event |
| `simple` | 167,887 | exactly one of each main step, nothing cancelled |
| `complex` | 15,241 | everything else |
| rejected (Phase 2) | 266 | bad dates |
| **Total** | **251,734** | equals all order items |

**What "open" really means.** It only means "not paid in this data".
- The data ends in January 2019, so late orders had no time to be paid. Of the items
  ordered in January 2018, 7.9% are open. For December 2018 it is 95.0%.
- 8,132 open items have a "Delete Purchase Order Item" event, so many of them may
  never be paid.

So never present "open" as unpaid debt or as a late payment.

**Columns to use with care.** For `complex` and `open` items with several goods
receipts, the time and user columns show only the **first** one. For `simple` items
there is only one, so they are exact. `last_price_change_at_utc` is the **last** one.

### Interview questions

**What is a star schema, and why did you use one?**
"One central fact table with small dimension tables around it. Queries need few
joins, and Power BI works best with this shape."

**What is the grain of your fact table?**
"One row per purchase order item. The source has one row per event, so I grouped
about 1.6 million events into about 251 thousand items."

**Why do you run the audit rules only on simple orders?**
"With one receipt, one invoice and one payment, I know exactly which payment belongs
to which delivery. With several of each, the data does not say how they match, so a
flag could be wrong. Simple items are about 67 percent of all order items."

**What do you do with the complex ones?**
"I report the count, so nobody thinks everything was checked. 15,241 items are not
covered by these rules."

**Why does the order of the status rules matter?**
"An item can fit more than one. A consignment item without a payment is out of scope
and also open. The first match wins, so each item is counted exactly once."

**Why a date table?**
"It has every day, also days without orders, so charts have no gaps. Power BI also
needs one for time calculations."
