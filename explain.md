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

The dbt models in `dbt/models/staging/` do the work, and dbt tests check the result (see "dbt" below).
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
that describe who and when. The dbt models in
`dbt/models/marts/` build it.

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

### Practice questions after Phase 3

**1. What is one row in `fact_po_item`, and how did we get there from events?**
"One row is one order item. I grouped the events by order item and used counts and
first times for each kind of event."

**2. A consignment item has no payment. Which status does it get?**
"`out_of_scope`. The CASE checks that first and stops at the first match, so it never
reaches `open`."

**3. Why run the rules only on `simple` items, and what about the `complex` ones?**
"With one receipt and one payment I know they belong together. For the 15,241 complex
items I do not, so I report that they were not checked."

## Phase 4: Audit rules and dashboard

Each rule is one short `SELECT` in `sql/rules/`. `src/audit.py` runs all four and
saves the result in `audit_findings`: one row per rule and order item.

| Rule | Condition | Flagged | Share of 167,887 simple items |
|---|---|---|---|
| 1. Paid before goods arrived | payment date < goods receipt date | 14 | 0.01% |
| 2. Price changed after ordering | last price change > order time | 7,639 | 4.55% |
| 3. Same person ordered and received | same user, and the user is human | 2,372 | 1.41% |
| 4. Ordered after the invoice | order date > date on the vendor's invoice | 2,381 | 1.42% |

Together that is 12,163 different order items (7.24%). 242 of them break more than one rule.
(Before rule 4 was added it was 9,931 items, 5.92%.)

**Rule 1.** `::date` removes the time, so the same day is not a violation. In the 14
cases the payment came 31 days early in the middle case (the median), and 162 days at most.
With Central European dates the result is also 14, so the time zone does not change it.

**Rule 2.** If the price never changed, the column is `NULL`. A comparison with `NULL`
is never true, so those items are left out. 26 items had a price change in the same
minute as the order. They are not flagged, because "after" cannot be proven.

**Rule 3.** The join to `dim_user` keeps only humans. It leaves out 128 items that a
batch user both created and received. Only 36 people are behind the 2,372 findings,
and 5 of them make up 1,953 (82%).

**Rule 4.** The date is the one on the vendor's invoice ("Vendor creates invoice"), not the day
the invoice arrived. Every simple item has it. Half of the 2,381 orders came 15 days or more
after the invoice, and the longest gap is 269 days. One vendor, `vendorID_0550`, has 1,139 of them (48%).

**What to check first.** 12,163 items are too many to check one by one, so
`sql/04_audit_priority.sql` gives points and ranks them:

| Reason | Points |
|---|---|
| Paid before goods arrived | 3 |
| Ordered after the invoice | 2 |
| Same person ordered and received | 2 |
| Price changed after ordering | 1 |
| Each gap of more than 30 days (rules 1 and 4) | 1 extra |

4 points or more is high (137 items), 2 or 3 is medium (4,499), 1 is low (7,527).
Items with the same score are ranked by the longest gap in days.

**The dashboard** is in `dashboard/`. It is saved as text files (a Power BI project), so
git can show every change. Page 1 is the overview, page 2 the
ranked "Check first" list, page 3 the flagged items in detail.

### Interview questions

**Does a flag prove that something is wrong?**
"No. It shows where to look. A price change can be a normal correction, and a small
office may have one person for both jobs. An auditor must check the documents."

**What was your most interesting finding?**
"The same-person rule. 2,372 orders were created and received by the same person, and
five users make up 82 percent of them. That is a segregation of duties question, and an
auditor can check five users much faster than two thousand orders."

**How did you choose the points?**
"It is my own judgement, not a standard. Money that left before the goods arrived is the
most serious, so it gets 3. A price change is often normal, so it gets 1. All points are in one
SQL file, so an audit team can change them."

**Why not use machine learning for the ranking?**
"The data does not say which orders were really a problem, so a model has nothing to learn
from. With points, I can explain every rank."

**Does "ordered after the invoice" mean fraud?**
"No. Often somebody bought first and did the paperwork later. But then the
order was not in the system when the vendor sent the invoice, so it is worth a check."

**What is segregation of duties?**
"One person should not control a whole process. If the same person orders and confirms
the delivery, they could confirm goods that never arrived."

**Why only 14 cases of paid before goods?**
"The rule only checks simple orders, which have one receipt and one payment. In a 3-way
match, the invoice is normally held until the goods are recorded, so few cases is what I
would expect."

**Why do you count distinct order items for the flag rate?**
"Because 242 items break more than one rule. Adding the four numbers would count them twice."

## Phase 5: Ask in English

```
question -> LLM writes SQL -> safety checks -> read-only database user -> answer + SQL
```

The LLM never gives the answer. It only writes the SQL, and the numbers come from the
database. The app always shows the SQL.

| Protection | How |
|---|---|
| Read only | The database user `procurement_reader` only has `SELECT` rights |
| Approved tables only | It has rights on 6 tables, and `EXPLAIN` lists the tables before the query runs |
| One statement | Must start with `SELECT` or `WITH`, and `;` is not allowed |
| Row limit | At most 200 rows |
| Timeout | 10 seconds |
| Missing data | The LLM must say so, and the app shows "I can't answer that" |

`config/metrics.md` is the only place where business words are defined, for example what
"flag rate" means and what is not in the data.

**Testing accuracy.** `evaluation/questions.py` has 25 questions: 20 with a correct SQL
answer and 5 that the data cannot answer. Each is asked with the definitions
(3 runs) and without them (1 run). We compare the **results**, not the SQL text, because two different
queries can both be right.

**Result (Gemini Flash-Lite, 2026-12-26):** 25 of 25 in all 3 runs with the
definitions, 18 of 25 in one run without. Details are in `evaluation/results.json`.

**A wrong answer that the test missed.** The live app once said that 5,081 orders were created and
received by the same person. The right answer is 2,372. The AI had counted orders of every status,
but the rule checks only simple orders. The same question had passed the test twice, because the AI
does not always write the same SQL. Now the definitions say: if a question matches an audit rule,
count from `audit_findings`, unless the user asks for all orders.

**Without the definitions.** Without definitions the LLM did not know what
"simple" means, counted purchase orders instead of order items, divided the flag rate by all
items (4.84% and not 7.24%), and gave an item number as the "most ordered product".

### Interview questions

**How do you stop the LLM from damaging the database?**
"I do not trust the LLM. The database user can only read six tables, so even a bad query
cannot change anything. My checks in Python are a second layer on top of that."

**Why not let the LLM answer directly?**
"It can invent numbers. Here every number comes from a query, and the user can read it."

**Why did you test with and without definitions?**
"To measure whether they help. A word like flag rate can be calculated in several ways.
Without a definition the LLM has to guess. The result was 25 of 25 with them, in 3 runs, and 18 of 25 without, in one run."

**Is your system 100% accurate?**
"No. It got 25 of 25 in three runs of my own small test. But before that, the live app gave a wrong
answer to a question that had passed. I found the cause, made the definition clearer and tested
three times. New questions can still fail, so the app always shows the SQL."

**Why do you run the test three times?**
"The AI can write different SQL for the same question. One good run can be luck. So I report every
run, not only the best one."

**Why Gemini and not another LLM?**
"It has a free tier, and a small model was enough. All LLM code is in one file, so I can
change the provider without touching the rest. For real client data I would not use a free tier."

**Is this RAG or an agent?**
"No. It is one LLM call that returns SQL. The definitions file is small enough to send
every time, so I do not need a search step."

## Phase 6: AI audit note

SQL has already flagged the item. The LLM gets a list of facts and writes a short text.
Then `check_note` reads every date, number and id in that text and compares it with the
database. If one does not match, the LLM gets one more try. If it fails again, the app
shows the problem and not the note.

### Interview questions

**What if the LLM invents a date?**
"The note is not shown. I tested it with wrong dates, wrong numbers, wrong ids and
numbers written as words."

**What can your check not catch?**
"It checks that a number exists in the facts, not that the sentence uses it correctly.
Swapping two real dates would pass. That is why the facts are shown next to the note."

**Who decides what is a violation?**
"Only the SQL rules. The LLM is not called at all for an item that was not flagged."

## Going online: Neon and Streamlit Community Cloud

Going online needs two places: one for the database and one for the app.

| Job | Choice | Why not the others |
|---|---|---|
| Database | Neon (free PostgreSQL) | Render's free database expires after 30 days |
| App | Streamlit Community Cloud (free) | Render needs more setup; Vercel is mainly for JavaScript websites |

Only the six tables the app needs (about 88 MB) go online. The raw data stays on my PC.
[plan.md](plan.md) shows which online steps are done.

### Interview questions

**Why Neon and not Render for the database?**
"Neon is free PostgreSQL with no time limit, so my SQL did not change. Render's free
database expires after 30 days and is then deleted, so my project link would stop working."

**Why not Vercel for the app?**
"My app is built with Streamlit, which needs a Python server that stays connected to the
browser. Vercel is mainly for JavaScript websites. Streamlit Community Cloud is made for
Streamlit apps, so it was the simplest choice."

**What is the downside of Neon?**
"The free database sleeps when nobody uses it, so the first visit can be slow. The online
data is also a copy: it changes only when I run `scripts/deploy_db.py` again."

**Would you use this setup for a real client?**
"No, not the free plans. A client needs backups, support and control over where the data
is stored. For a portfolio with public data, free hosting is enough."

## Automatic tests: GitHub Actions

On every push, GitHub starts a fresh Linux computer and does what `.github/workflows/tests.yml` says:

```
get the code -> start PostgreSQL 18 -> install packages -> create 2 database users
-> run 5,000 made-up orders through the pipeline -> run the tests
```

It takes about a minute. The badge in the README is green if the tests passed and red if they failed.
No real LLM is called, so it needs no API key and costs nothing.

### Interview questions

**What is CI?**
"Continuous integration. Every time I push code, all tests run automatically on a clean
computer. So I find out quickly if a change broke something."

**Why is that better than running the tests on your PC?**
"I can forget to run them. And a clean computer shows if my code only works because of
something installed on my PC. Mine is Windows and GitHub's is Linux, so both are tested."

**Where does the test data come from?**
"A script makes 5,000 orders with known problems, for example paid too early or the same
person twice. They go through the same code as the real data."

**There is a password in the workflow file. Is that a problem?**
"No. It belongs to a database that exists for one minute during the test. Real passwords
are only in `.env` and in the hosting settings, never in git."

**Does a red badge stop the live app from updating?**
"No. Streamlit updates on every push, even if a test fails. In a real team I would only
allow changes into the main branch after the tests pass."

## dbt: phases 2 and 3

dbt is a tool for SQL steps. I write one `SELECT` per table, and dbt creates the tables in the
right order and tests them.

```
raw_events -> bad_items -> rejected_events
                        -> clean_events -> dim_vendor, dim_user -> tests -> moved into place
                                        -> fact_po_item
              dim_date
```

| Where | What |
|---|---|
| `dbt/models/staging/` | cleaning: `bad_items`, `rejected_events`, `clean_events` |
| `dbt/models/marts/` | star schema: `fact_po_item` and the 3 dimensions |
| `.yml` files next to them | descriptions and simple tests |
| `dbt/tests/` | 5 tests written as SQL: a test fails if it returns any row |
| `src/transform.py` | starts dbt, then moves the tables into place |

**`ref()` and `source()`.** Instead of a table name I write `{{ ref('clean_events') }}`. From
this dbt knows which table must be built first. `source()` is for tables that dbt did not
make, here only `raw_events`.

**All or nothing.** dbt replaces tables one by one, so a failed test could leave a mix of new
and old tables. That is why dbt builds in its own schema, `public_dbt`. Only if all 54 tests
pass, one transaction moves the tables to `public`. If a test fails, the old tables stay.

**Proof that nothing changed.** I built the tables with dbt next to the old ones and compared
every row in both directions with `EXCEPT ALL`. All 6 tables had 0 differences.

### Interview questions

**What is dbt, and why did you use it?**
"It organises SQL steps. Each table is one SELECT, dbt works out the order, and tests sit next
to the tables. My first version was SQL files started by Python. It worked, but I had to
manage the order and the checks myself."

**Which dbt tests do you have?**
"The four built-in ones: `unique`, `not_null`, `accepted_values` and `relationships`. And five
of my own, for example that clean plus rejected must equal raw."

**How did you move to dbt without breaking anything?**
"On a separate branch. I built the new tables next to the old ones and compared every row.
There were zero differences, so the audit results stay the same."

**What happens if a dbt test fails?**
"The run stops and the old tables stay. I tested it: I removed one event on purpose, and the
test that counts all events failed."

**Does dbt load the data?**
"No. dbt only transforms data that is already in the database. Python loads the raw data, and
the audit rules are still plain SQL files."
