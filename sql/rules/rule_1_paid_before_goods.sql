-- RULE 1: Paid before goods arrived
-- The invoice was cleared (paid) on an earlier DAY than the goods receipt.
-- We compare dates, not times: the order of events inside one day is not reliable.
SELECT po_item_id
FROM fact_po_item
WHERE status = 'simple'
  AND clear_invoice_at_utc::date < goods_receipt_at_utc::date;
