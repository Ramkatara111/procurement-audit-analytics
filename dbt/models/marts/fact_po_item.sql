-- One row per order item, with its status.
{{ config(indexes=[{'columns': ['po_item_id'], 'unique': true}]) }}

-- Step 1: many events -> one row per order item.
WITH item AS (
    SELECT po_item_id,
           -- These never change inside an item, so min() just picks the one value.
           min(po_number)             AS po_number,
           min(item_number)           AS item_number,
           min(vendor_id)             AS vendor_id,
           min(company)               AS company,
           min(document_type)         AS document_type,
           min(item_type)             AS item_type,
           min(item_category)         AS item_category,
           min(spend_classification)  AS spend_classification,
           min(spend_area)            AS spend_area,
           min(sub_spend_area)        AS sub_spend_area,
           (array_agg(net_worth_eur ORDER BY event_index DESC))[1] AS net_worth_eur,

           count(*) AS event_count,
           count(*) FILTER (WHERE activity = 'Create Purchase Order Item') AS created_count,
           count(*) FILTER (WHERE activity = 'Record Goods Receipt')       AS goods_receipt_count,
           count(*) FILTER (WHERE activity = 'Record Invoice Receipt')     AS invoice_receipt_count,
           count(*) FILTER (WHERE activity = 'Clear Invoice')              AS clear_invoice_count,
           count(*) FILTER (WHERE activity LIKE 'Cancel %')                AS cancel_count,
           count(*) FILTER (WHERE activity = 'Change Price')               AS price_change_count,

           min(event_time_utc) FILTER (WHERE activity = 'Create Purchase Order Item') AS created_at_utc,
           min(event_time_utc) FILTER (WHERE activity = 'Record Goods Receipt')       AS goods_receipt_at_utc,
           min(event_time_utc) FILTER (WHERE activity = 'Record Invoice Receipt')     AS invoice_receipt_at_utc,
           min(event_time_utc) FILTER (WHERE activity = 'Clear Invoice')              AS clear_invoice_at_utc,
           min(event_time_utc) FILTER (WHERE activity = 'Vendor creates invoice')     AS vendor_invoice_at_utc,
           max(event_time_utc) FILTER (WHERE activity = 'Change Price')               AS last_price_change_at_utc,

           (array_agg(user_id ORDER BY event_index) FILTER (WHERE activity = 'Create Purchase Order Item'))[1] AS created_by,
           (array_agg(user_id ORDER BY event_index) FILTER (WHERE activity = 'Record Goods Receipt'))[1]       AS goods_received_by,
           (array_agg(user_id ORDER BY event_index) FILTER (WHERE activity = 'Record Invoice Receipt'))[1]     AS invoice_received_by,
           (array_agg(user_id ORDER BY event_index) FILTER (WHERE activity = 'Clear Invoice'))[1]              AS invoice_cleared_by
    FROM {{ ref('clean_events') }}
    GROUP BY po_item_id
)
-- Step 2: add the status. CASE stops at the first line that fits.
SELECT po_item_id, po_number, item_number, vendor_id,
       created_at_utc::date AS order_date, company,
       document_type, item_type, item_category, spend_classification, spend_area,
       sub_spend_area,
       CASE
           WHEN item_category IN ('2-way match', 'Consignment') THEN 'out_of_scope'
           WHEN clear_invoice_count = 0                         THEN 'open'
           WHEN created_count = 1
            AND goods_receipt_count = 1
            AND invoice_receipt_count = 1
            AND clear_invoice_count = 1
            AND cancel_count = 0                                THEN 'simple'
           ELSE 'complex'
       END AS status,
       net_worth_eur,   -- value at the last event, anonymised
       -- How many times each thing happened.
       event_count::integer, created_count::integer, goods_receipt_count::integer,
       invoice_receipt_count::integer, clear_invoice_count::integer,
       cancel_count::integer, price_change_count::integer,
       -- First time and first user. For simple items there is only one of each.
       created_at_utc, created_by,
       goods_receipt_at_utc, goods_received_by, invoice_receipt_at_utc,
       invoice_received_by, clear_invoice_at_utc, invoice_cleared_by,
       last_price_change_at_utc,  -- LAST change, so it can be compared with the order time
       vendor_invoice_at_utc      -- the date on the vendor's invoice, not the day we received it
FROM item
