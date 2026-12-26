-- RULE 4: Ordered after the invoice
-- The purchase order was created on a later DAY than the date on the vendor's invoice.
-- It can mean that somebody bought first and did the paperwork later.
SELECT po_item_id
FROM fact_po_item
WHERE status = 'simple'
  AND created_at_utc::date > vendor_invoice_at_utc::date;
