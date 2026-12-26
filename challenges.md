# Challenges

Real problems only. Each entry: problem, cause, fix, what I learned.

## Phase 1

### 1. The 728 MB file is one single line
- **Problem:** `head -n 100` returned one line, and a `grep` count on only 60 MB of the file ran past 2 minutes and had to be stopped.
- **Cause:** the XES file has no line breaks at all. Tools like `head` and `grep` work line by line, so they treated everything as one huge line.
- **Fix:** read by bytes, not lines. A small Python scan of the whole file (memory-mapped, with a regular expression) counted order items and events in 4.3 seconds.
- **Learned:** look at how a file is physically built before choosing a tool. "First 100 lines" only makes sense if the file has lines.

### 2. The password prompt looked broken
- **Problem:** during database setup, typing the PostgreSQL password showed nothing, so it seemed that the keys did not work.
- **Cause:** the script used Python's `getpass`, which hides every key and shows no dots.
- **Fix:** the script now opens a small window that shows `*` for each key. The setup then worked.
- **Learned:** secure is not enough. A tool must also show the user that it is working.

## Phase 2

No real problem came up in this phase, so there is nothing to record.

## Phase 3

No real problem came up in this phase, so there is nothing to record.

## Phases 4 to 6

### 3. Power BI refused to open the dashboard
- **Problem:** Power BI showed "TMDL Format Error: InvalidValueFormat" for `model.tmdl`, line 3, and opened an empty report.
- **Cause:** one setting had a value that does not exist: `powerBIDataSource_V3`. The right value is `powerBI_V3`. The report files had been checked against Microsoft's schemas, but the data model files could not be checked outside Power BI.
- **Fix:** corrected the value. The dashboard then opened, loaded the data, and its numbers matched the database.
- **Learned:** a file is only proven when the real program opens it. The error message gave the exact file and line, so read it first.

## dbt

### 4. The pipeline looked frozen
- **Problem:** the first run with dbt showed one line and then nothing, so it seemed to be stuck.
- **Cause:** dbt runs in quiet mode, and the full data takes about 2 minutes. The database and dbt's own files showed that it was working, and it finished normally.
- **Fix:** the script now says that dbt is working and how long it takes.
- **Learned:** a slow step must say that it is slow. It is the same lesson as the password prompt.

## After the launch

### 5. The live app gave a wrong answer that my test had missed
- **Problem:** "How many orders were created and received by the same person?" returned 5,081 on the live app. The right answer is 2,372.
- **Cause:** the AI built the rule again from `fact_po_item` and counted orders of every status. The audit rule checks only simple orders. The definitions listed the rules, but did not say that such questions must be counted from `audit_findings`. My test has the same question, and it had passed twice, because the AI does not always write the same SQL.
- **Fix:** the definitions now say it clearly: count from `audit_findings`, unless the user asks for all orders. The test now runs 3 times and saves every run. The results were 25, 25 and 25 of 25.
- **Learned:** one perfect test run is not proof when the answers can change. A wrong number also looks as normal as a right one, so the SQL must always be visible.
