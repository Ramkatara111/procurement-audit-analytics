-- The audit rules compare these columns, so a simple item must have all of them.
SELECT po_item_id FROM {{ ref('fact_po_item') }}
WHERE status = 'simple'
  AND (goods_receipt_at_utc IS NULL OR goods_received_by IS NULL
    OR invoice_receipt_at_utc IS NULL OR clear_invoice_at_utc IS NULL)
