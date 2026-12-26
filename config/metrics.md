# Metric definitions

This is the only place where business words are defined. The app sends it to the LLM.

## Words
- **order item**: one row of `fact_po_item`. "Orders" in a question means order items, unless it says "purchase orders". A purchase order is one distinct `po_number`.
- **vendor**: count and group by `vendor_id`. Vendor names are not unique.
- **status** (`fact_po_item.status`):
  - `out_of_scope`: 2-way match or consignment
  - `open`: no "Clear Invoice" event in the data. It does not mean unpaid debt or late.
  - `simple`: exactly one order, goods receipt, invoice receipt and payment, nothing cancelled
  - `complex`: everything else
- **paid**: the invoice was cleared, so `clear_invoice_count > 0`. The payment time is `clear_invoice_at_utc`.
- **received**: `goods_receipt_count > 0`. The time of the first receipt is `goods_receipt_at_utc`.
- **ordered in a period**: use `order_date`.
- **human user**: `dim_user.user_type = 'human'`. `batch` is an automatic job, `none` means no user is known.

## Audit rules
Results are in `audit_findings`, one row per rule and order item. Rules run only on `simple` items.

**If a question describes one of these rules, even in other words, count the rows of that rule in `audit_findings`.**
Do not rebuild the rule from `fact_po_item`: that also counts items that are not `simple`, which the rules do not check.
Say in the explanation that only simple orders are checked.
Only exception: the user clearly asks for all orders or for another status. Then use `fact_po_item` with the same condition.

- `rule_1_paid_before_goods`: paid on an earlier day than the goods receipt
- `rule_2_price_changed`: price changed after the order was created
- `rule_3_same_person`: `created_by = goods_received_by`, and this user is human (`dim_user.user_type = 'human'`). Batch users and `NONE` are not a person
- `rule_4_ordered_after_invoice`: the order was created on a later day than the date on the vendor's invoice
- **flagged item**: an item with at least one row in `audit_findings`. Count `DISTINCT po_item_id`, because one item can break more than one rule.
- **flag rate**: flagged items divided by all `simple` items, in percent.

## What to check first
Results are in `audit_priority`, one row per flagged item.
- **priority**: `high` (risk_score 4 or more), `medium` (2 or 3), `low` (1).
- **check first**: order by `check_rank`. 1 comes first, and equal items share a rank.
- **risk_score**: points for the broken rules. It is not a probability of fraud.

## Calculations
- **days between two events**: subtract dates, for example `clear_invoice_at_utc::date - goods_receipt_at_utc::date`.
- **percent**: 0 to 100, rounded to 2 decimals.
- **weekend**: `dim_date.is_weekend`, joined on `order_date`.

## Not in the data: say that it cannot be answered
- Payment due dates, so no late or overdue payments
- Real money. `net_worth_eur` is anonymised, so never give savings, losses or spend as real euros
- Names, countries or contacts of real vendors or people, product names, quantities, budgets
- Why something happened, or whether it was fraud
- Anything outside orders created in 2018 and January 2019
- Rejected order items. They are not in the approved tables
