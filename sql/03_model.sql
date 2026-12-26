-- Phase 3: star schema. One fact table and three dimensions.

CREATE TABLE IF NOT EXISTS dim_vendor (
    vendor_id    TEXT PRIMARY KEY,
    vendor_name  TEXT NOT NULL          -- not unique: always join on vendor_id
);

CREATE TABLE IF NOT EXISTS dim_user (
    user_id    TEXT PRIMARY KEY,
    user_type  TEXT NOT NULL CHECK (user_type IN ('human', 'batch', 'none'))
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_day      DATE    PRIMARY KEY,
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    month_start   DATE    NOT NULL,     -- sorts months correctly in a chart
    weekday       INTEGER NOT NULL,     -- 1 = Monday ... 7 = Sunday
    is_weekend    BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_po_item (
    po_item_id                TEXT PRIMARY KEY,
    po_number                 TEXT NOT NULL,
    item_number               TEXT NOT NULL,
    vendor_id                 TEXT NOT NULL REFERENCES dim_vendor,
    order_date                DATE NOT NULL REFERENCES dim_date,
    company                   TEXT NOT NULL,
    document_type             TEXT NOT NULL,
    item_type                 TEXT NOT NULL,
    -- A new, unknown category must stop the load, not slip into a wrong status.
    item_category             TEXT NOT NULL CHECK (item_category IN (
                                  '3-way match, invoice before GR',
                                  '3-way match, invoice after GR',
                                  '2-way match', 'Consignment')),
    spend_classification      TEXT,
    spend_area                TEXT,
    sub_spend_area            TEXT,
    status                    TEXT NOT NULL CHECK (status IN (
                                  'out_of_scope', 'open', 'simple', 'complex')),
    net_worth_eur             NUMERIC NOT NULL,   -- value at the last event, anonymised

    -- How many times each thing happened.
    event_count               INTEGER NOT NULL,
    created_count             INTEGER NOT NULL,
    goods_receipt_count       INTEGER NOT NULL,
    invoice_receipt_count     INTEGER NOT NULL,
    clear_invoice_count       INTEGER NOT NULL,
    cancel_count              INTEGER NOT NULL,
    price_change_count        INTEGER NOT NULL,

    -- First time and first user. For simple items there is only one of each.
    created_at_utc            TIMESTAMP NOT NULL,
    created_by                TEXT NOT NULL REFERENCES dim_user,
    goods_receipt_at_utc      TIMESTAMP,
    goods_received_by         TEXT REFERENCES dim_user,
    invoice_receipt_at_utc    TIMESTAMP,
    invoice_received_by       TEXT REFERENCES dim_user,
    clear_invoice_at_utc      TIMESTAMP,
    invoice_cleared_by        TEXT REFERENCES dim_user,

    -- LAST price change, so it can be compared with the order time.
    last_price_change_at_utc  TIMESTAMP
);

-- Added later for rule 4. ALTER also works on a table that already exists.
-- It is the date on the vendor's invoice, not the day we received it.
ALTER TABLE fact_po_item ADD COLUMN IF NOT EXISTS vendor_invoice_at_utc TIMESTAMP;

TRUNCATE fact_po_item, dim_vendor, dim_user, dim_date;

INSERT INTO dim_vendor
SELECT DISTINCT vendor_id, vendor_name FROM clean_events;

INSERT INTO dim_user
SELECT DISTINCT user_id,
       CASE WHEN user_id = 'NONE'        THEN 'none'
            WHEN user_id LIKE 'batch%'   THEN 'batch'
            WHEN user_id LIKE 'user%'    THEN 'human'
       END                               -- anything else is NULL, which stops the load
FROM clean_events;

-- Every day of 2018 and 2019, also days without events, so charts have no gaps.
INSERT INTO dim_date
SELECT d::date,
       extract(year    FROM d),
       extract(quarter FROM d),
       extract(month   FROM d),
       date_trunc('month', d)::date,
       extract(isodow  FROM d),
       extract(isodow  FROM d) >= 6
FROM generate_series(TIMESTAMP '2018-01-01', TIMESTAMP '2019-12-31', INTERVAL '1 day') AS d;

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
    FROM clean_events
    GROUP BY po_item_id
)
-- Step 2: add the status. CASE stops at the first line that fits.
INSERT INTO fact_po_item (
    po_item_id, po_number, item_number, vendor_id, order_date, company,
    document_type, item_type, item_category, spend_classification, spend_area,
    sub_spend_area, status, net_worth_eur, event_count, created_count,
    goods_receipt_count, invoice_receipt_count, clear_invoice_count,
    cancel_count, price_change_count, created_at_utc, created_by,
    goods_receipt_at_utc, goods_received_by, invoice_receipt_at_utc,
    invoice_received_by, clear_invoice_at_utc, invoice_cleared_by,
    last_price_change_at_utc, vendor_invoice_at_utc)
SELECT po_item_id, po_number, item_number, vendor_id, created_at_utc::date, company,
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
       END,
       net_worth_eur, event_count, created_count,
       goods_receipt_count, invoice_receipt_count, clear_invoice_count,
       cancel_count, price_change_count, created_at_utc, created_by,
       goods_receipt_at_utc, goods_received_by, invoice_receipt_at_utc,
       invoice_received_by, clear_invoice_at_utc, invoice_cleared_by,
       last_price_change_at_utc, vendor_invoice_at_utc
FROM item;
