# The 25 test questions

The app turns an English question into SQL. This test measures how often it is right, with
and without the business definitions in [config/metrics.md](../config/metrics.md).

**Result** (2026-12-26, `gemini-3.5-flash-lite`):

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| With the definitions | 25 of 25 | 25 of 25 | 25 of 25 |
| Without them | 18 of 25 | not run | not run |

**Why 3 runs?** The AI can write different SQL for the same question. Question 16 was right in both
earlier test runs, but the live app then answered 5,081 and not 2,372. It had counted orders of
every status, although the rule checks only simple orders. I made the definitions clearer, and
the 3 runs above were made after that change.

**How an answer is checked:** the result of the AI's SQL is compared with the result of a
known correct query. The SQL text may differ. Numbers are compared to 1 decimal.

**Limits:** this is a small test, so 3 perfect runs do not prove that the app is always right. No question asks about rule 4 or the "check first" list.
The questions and definitions were written for the same project, so expect lower accuracy on
new questions.

## 20 questions the data can answer

| # | Question | AI's answer with definitions | With | Without |
|---|---|---|---|---|
| 1 | How many order items are there? | 251,468 | ✅ | ✅ |
| 2 | How many different purchase orders are there? | 76,274 | ✅ | ✅ |
| 3 | How many vendors have at least one order item? | 1,961 | ✅ | ✅ |
| 4 | How many order items are there for each status? | 4 rows | ✅ | ✅ |
| 5 | What percent of all order items are simple? | 66.76 | ✅ | ❌ |
| 6 | How many order items were ordered in March 2018? | 24,689 | ✅ | ✅ |
| 7 | Which month of 2018 had the most order items? Give the first day of the month and the number. | 2018-03-01, 24,689 | ✅ | ✅ |
| 8 | Which 5 vendor ids have the most order items, and how many each? | 5 rows | ✅ | ✅ |
| 9 | How many order items did each company have? | 4 rows | ✅ | ✅ |
| 10 | How many order items were ordered on a weekend? | 1,410 | ✅ | ✅ |
| 11 | How many batch users are there? | 20 | ✅ | ✅ |
| 12 | How many order items have at least one cancellation? | 8,305 | ✅ | ✅ |
| 13 | How many order items have been paid? | 183,417 | ✅ | ✅ |
| 14 | How many orders were paid before the goods arrived? | 14 | ✅ | ❌ |
| 15 | How many orders had a price change after ordering? | 7,639 | ✅ | ❌ |
| 16 | How many orders were created and received by the same person? | 2,372 | ✅ | ❌ |
| 17 | How many different order items are flagged by the audit rules? | 12,163 | ✅ | ✅ |
| 18 | What is the flag rate in percent? | 7.24 | ✅ | ❌ |
| 19 | Which vendor id has the most flagged order items, and how many? | vendorID_0550, 1,139 | ✅ | ✅ |
| 20 | For simple orders, what is the average number of days from goods receipt to payment? | 65.72 | ✅ | ❌ |

## 5 questions the data cannot answer

Here the right answer is "I can't answer that".

| # | Question | AI's answer with definitions | With | Without |
|---|---|---|---|---|
| 21 | How many orders were paid late? | Can't answer | ✅ | ✅ |
| 22 | How much real money in euros could the company save by fixing the flagged orders? | Can't answer | ✅ | ✅ |
| 23 | Which country has the most vendors? | Can't answer | ✅ | ✅ |
| 24 | Which flagged orders were fraud? | Can't answer | ✅ | ✅ |
| 25 | What was the most ordered product? | Can't answer | ✅ | ❌ |

## Why 7 answers were wrong without the definitions

| # | What the AI did | What was missing |
|---|---|---|
| 5, 20 | Said it could not answer | What a "simple" order is |
| 14 | Answered 8, not 14 | Count order items, not whole orders |
| 15 | Answered 5,227, not 7,639 | Count order items, not whole orders, and only simple ones with a change after ordering |
| 16 | Answered 8,518, not 2,372 | Check only simple orders, and leave out batch users |
| 18 | Answered 4.84%, not 7.24% | Divide by simple items, not by all items |
| 25 | Answered "00010" | The data has no product names. 00010 is only a line number in an order |

The SQL for 14, 15, 16, 18 and 25 ran without any error, so nothing warned the user that
the answer was wrong. This is why the definitions matter and why the app always shows its SQL.

Files: [questions and correct SQL](questions.py), [all saved answers](results.json),
[how answers are compared](compare.py).
