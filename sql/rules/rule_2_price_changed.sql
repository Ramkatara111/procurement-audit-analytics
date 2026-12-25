-- RULE 2: Price changed after ordering
-- If the price never changed, the column is NULL. NULL > time is not true,
-- so those orders are left out without an extra condition.
SELECT po_item_id
FROM fact_po_item
WHERE status = 'simple'
  AND last_price_change_at_utc > created_at_utc;
