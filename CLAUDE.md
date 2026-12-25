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
Python 3.14, PostgreSQL 18, plain SQL files, Power BI, Streamlit, one LLM API.
Do not add Airflow, Kafka, Spark, RAG or agents. Do not use pm4py.

## Commands (PowerShell, from this folder)
```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\setup_db.py       # once: creates database and .env
.\.venv\Scripts\python.exe run.py --sample 1000      # quick test, no load
.\.venv\Scripts\python.exe run.py                    # full pipeline
.\.venv\Scripts\python.exe run.py --from-phase 3     # start at a later phase, reuse earlier results
.\.venv\Scripts\python.exe -m pytest                 # tests
```

## Rules
- One phase at a time. Explain the approach before coding. Stop after each phase
  until the owner says "next". End each phase with 3 questions to check understanding.
- After each phase: tests pass, update all five documents, commit.
- **Phase 4 SQL is written by the owner.** Give the task and hints, then review.
  Do not show the answer unless asked.
- One command (`run.py`) must run phases 1 to 4.
- Never invent results. Show real output.
- Never commit `.env`, passwords, API keys or `data/`.
- The folder path contains spaces: quote all paths.

## Tables
- `raw_events`: source as text. `clean_events`: correct types. `rejected_events`: bad items with a reason.
- `fact_po_item`: one row per order item, with `status`. `dim_vendor`, `dim_user`, `dim_date`.
- "open" means not paid in this data, never "unpaid debt" or "late".

## Data rules
- 251,734 order items (`<trace>`), 1,595,923 events (`<event>`).
- Money values are anonymised: never claim real euro savings.
- There is no payment due date: never calculate "late payments".
- Do not shift times to another time zone. The file says `Z` (UTC).
- Never delete rows silently. Rejected rows go to a table with a reason.
- The LLM never decides what is a violation. SQL does.
