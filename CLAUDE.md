# Procurement Audit Analytics

Portfolio project for data engineer and analyst roles. The owner must be able to
explain every part in an interview, so keep code short and simple.

Load real purchase order data (BPI Challenge 2019), find risky orders with SQL
rules, show them in Power BI, and answer questions asked in English.

## Where to look
- [plan.md](plan.md): phases, checklist, **current state**
- [decision.md](decision.md): choices, options, reasons, downsides
- [explain.md](explain.md): how it works, interview questions and answers
- [challenges.md](challenges.md): real problems only, never invented

## Stack
Python 3.14, PostgreSQL 18, dbt (phases 2 and 3), plain SQL files (phase 4), Power BI, Streamlit, one LLM API.
Do not add Airflow, Kafka, Spark, RAG or agents. Do not use pm4py.

## Commands (PowerShell, from this folder)
```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-pipeline.txt
.\.venv\Scripts\python.exe scripts\setup_db.py       # once: creates database and .env
.\.venv\Scripts\python.exe run.py --sample 1000      # quick test, no load
.\.venv\Scripts\python.exe run.py                    # full pipeline
.\.venv\Scripts\python.exe run.py --from-phase 4     # start at a later phase, reuse earlier results
.\.venv\Scripts\python.exe -m pytest                 # tests
.\.venv\Scripts\python.exe scripts\run_sql.py sql\rules\rule_1_paid_before_goods.sql   # try a query, read-only
.\.venv\Scripts\python.exe scripts\setup_reader.py   # once: read-only user for app and Power BI
.\.venv\Scripts\python.exe scripts\deploy_db.py       # copy the 6 app tables to the online database (Neon)
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost    # the app
.\.venv\Scripts\python.exe -m evaluation.run_evaluation # 3 runs, 75 Gemini calls, 6 minutes: ask first. Report every run
```

## Rules
- The owner wants finished work, not exercises (changed 2026-12-26). Do the work, explain it
  in `explain.md`, and ask only for passwords, keys or steps that only they can do.
- After each phase: tests pass, update all five documents, commit.
- Every push runs the tests on GitHub (`.github/workflows/tests.yml`) with made-up orders from `scripts/make_sample_data.py`.
- A push updates the live app. If it needs a new table or column, run `deploy_db.py` first.
- One command (`run.py`) must run phases 1 to 4.
- Never invent results. Show real output.
- Never commit `.env`, passwords, API keys or `data/`.
- The folder path contains spaces: quote all paths.

## Tables
- dbt project in `dbt/`, started by `src/transform.py`: builds and tests in schema `public_dbt`, then moves the tables to `public`.
- `requirements.txt` is for the live app. `requirements-pipeline.txt` adds dbt.
- `raw_events`: source as text. `clean_events`: correct types. `rejected_events`: bad items with a reason.
- `fact_po_item`: one row per order item, with `status`. `dim_vendor`, `dim_user`, `dim_date`.
- "open" means not paid in this data, never "unpaid debt" or "late".

- `audit_findings`: one row per rule and flagged item. Rules are in `sql/rules/`.
- `audit_priority`: one row per flagged item, ranked. Points are only in `sql/04_audit_priority.sql`.
- LLM code only in `src/llm.py`. Business words only in `config/metrics.md`.
- `dashboard/`: Power BI project (PBIP), text files.

## Data rules
- 251,734 order items (`<trace>`), 1,595,923 events (`<event>`).
- Money values are anonymised: never claim real euro savings.
- There is no payment due date: never calculate "late payments".
- Do not shift times to another time zone. The file says `Z` (UTC).
- Never delete rows silently. Rejected rows go to a table with a reason.
- The LLM never decides what is a violation. SQL does.
