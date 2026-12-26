# Procurement Audit Analytics

[![tests](https://github.com/Ramkatara111/procurement-audit-analytics/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Ramkatara111/procurement-audit-analytics/actions/workflows/tests.yml)

Finds risky purchase orders in real data (BPI Challenge 2019: 251,734 order items,
1.6 million events) with SQL rules, shows them in Power BI, and answers questions in English.

**Try the app: [procurement-audit.streamlit.app](https://procurement-audit.streamlit.app/)**
(free hosting, so the first visit can be slow)

```
XES file -> CSV -> PostgreSQL (raw -> clean -> star schema -> audit findings) -> Power BI
                                                                              -> Streamlit app + LLM
```

| Finding (only simple orders are checked) | Order items |
|---|---|
| Paid before goods arrived | 14 |
| Price changed after ordering | 7,639 |
| Same person ordered and received | 2,372 |
| Ordered after the invoice | 2,381 |

Together that is 12,163 different items. A simple point score ranks them, so an auditor can
start with the **137 high priority** items ([how it works](explain.md)).

| Questions in English (25 with known answers) | Correct |
|---|---|
| With my metric definitions, run 1 | 25 (100%) |
| With my metric definitions, run 2 | 25 (100%) |
| With my metric definitions, run 3 | 25 (100%) |
| Without them, one run | 18 (72%) |

This is a small test, not proof. The live app once gave a wrong answer to a question that had
passed the test ([what happened](challenges.md)), so the app always shows its SQL.

See [all 25 questions, the results and why 7 were wrong](evaluation/README.md).

A flag means "check this item", not "something is wrong". Money values are anonymised.

## Dashboard
**Overview.** Order items with bad dates (266) are left out, so the total is 251,468.
The screenshots use Indian number format: 2,51,468 is 251,468.

![Overview page: 12,163 of 167,887 simple items are flagged, a flag rate of 7.24%](screenshots/overview.png)

**Check first.** Every flagged item, ranked by a simple point score.

![Check first page: 137 high, 4,499 medium and 7,527 low priority items, with a ranked table](screenshots/check_first.png)

**Flagged items.** Vendors and users are anonymous ids from the source data.

![Flagged items page: top 10 vendors, top 10 users and a table with every flagged item](screenshots/flagged_items.png)

## Run it (Windows, PostgreSQL 18, Python 3.14)
Put `BPI_Challenge_2019.xes` in `data/raw/`, then:
```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-pipeline.txt
.\.venv\Scripts\python.exe scripts\setup_db.py       # once, asks for the postgres password
.\.venv\Scripts\python.exe scripts\setup_reader.py   # once, creates the read-only user
.\.venv\Scripts\python.exe run.py                    # phases 1 to 4
.\.venv\Scripts\python.exe -m pytest                 # tests
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost   # app, needs GEMINI_API_KEY in .env
```
Dashboard: open `dashboard/ProcurementAudit.pbip` in Power BI Desktop.

The cleaning and the star schema are built and tested with **dbt** ([models and tests](dbt)).

More: [how it works](explain.md), [decisions](decision.md), [problems and fixes](challenges.md), [plan](plan.md).
