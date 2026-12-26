-- Phase 4: one row per flagged order item, ranked by what to check first.
-- The points are my own judgement, not a standard. Change them only here.
CREATE TABLE IF NOT EXISTS audit_priority (
    po_item_id                 TEXT PRIMARY KEY,
    check_rank                 INTEGER NOT NULL,   -- 1 = check first, equal items share a rank
    priority                   TEXT NOT NULL CHECK (priority IN ('high', 'medium', 'low')),
    risk_score                 INTEGER NOT NULL,
    reasons                    TEXT NOT NULL,
    days_paid_before_goods     INTEGER,            -- NULL if rule 1 did not flag it
    days_ordered_after_invoice INTEGER             -- NULL if rule 4 did not flag it
);

TRUNCATE audit_priority;

WITH points (rule_name, points, reason) AS (
    VALUES ('rule_1_paid_before_goods',     3, 'Paid before goods arrived'),
           ('rule_4_ordered_after_invoice', 2, 'Ordered after the invoice'),
           ('rule_3_same_person',           2, 'Same person ordered and received'),
           ('rule_2_price_changed',         1, 'Price changed after ordering')
),
-- Step 1: many findings -> one row per order item.
item AS (
    SELECT a.po_item_id,
           sum(p.points) AS points,
           string_agg(p.reason, '; ' ORDER BY p.points DESC, p.reason) AS reasons,
           max(f.goods_receipt_at_utc::date - f.clear_invoice_at_utc::date)
               FILTER (WHERE a.rule_name = 'rule_1_paid_before_goods')     AS days_paid_before_goods,
           max(f.created_at_utc::date - f.vendor_invoice_at_utc::date)
               FILTER (WHERE a.rule_name = 'rule_4_ordered_after_invoice') AS days_ordered_after_invoice
    FROM audit_findings a
    JOIN fact_po_item f USING (po_item_id)
    LEFT JOIN points p USING (rule_name)   -- a rule without points gives NULL and stops the load
    GROUP BY a.po_item_id
),
-- Step 2: one extra point for each gap of more than 30 days.
scored AS (
    SELECT *,
           points
             + CASE WHEN days_paid_before_goods     > 30 THEN 1 ELSE 0 END
             + CASE WHEN days_ordered_after_invoice > 30 THEN 1 ELSE 0 END AS risk_score
    FROM item
)
-- Step 3: rank by score, then by the longest gap in days.
INSERT INTO audit_priority
SELECT po_item_id,
       rank() OVER (ORDER BY risk_score DESC,
                    coalesce(greatest(days_paid_before_goods, days_ordered_after_invoice), 0) DESC),
       CASE WHEN risk_score >= 4 THEN 'high'
            WHEN risk_score >= 2 THEN 'medium'
            ELSE 'low' END,
       risk_score, reasons, days_paid_before_goods, days_ordered_after_invoice
FROM scored;
