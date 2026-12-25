-- Phase 2: split raw_events into clean_events and rejected_events.
-- raw_events is only read, never changed.

CREATE TABLE IF NOT EXISTS clean_events (
    po_item_id              TEXT      NOT NULL,  -- purchase order number + item number
    po_number               TEXT      NOT NULL,
    item_number             TEXT      NOT NULL,  -- text, so '00001' keeps its zeros
    item_type               TEXT      NOT NULL,
    item_category           TEXT      NOT NULL,
    document_type           TEXT      NOT NULL,
    document_category       TEXT      NOT NULL,
    company                 TEXT      NOT NULL,
    source_system           TEXT      NOT NULL,
    vendor_id               TEXT      NOT NULL,
    vendor_name             TEXT      NOT NULL,
    spend_classification    TEXT,                -- empty in the source for some items
    spend_area              TEXT,
    sub_spend_area          TEXT,
    gr_based_invoice        BOOLEAN   NOT NULL,
    goods_receipt_expected  BOOLEAN   NOT NULL,
    event_index             INTEGER   NOT NULL,
    activity                TEXT      NOT NULL,
    event_time_utc          TIMESTAMP NOT NULL,  -- UTC, no time zone attached, so it never shifts
    user_id                 TEXT      NOT NULL,
    net_worth_eur           NUMERIC   NOT NULL,  -- anonymised value, not real euros
    PRIMARY KEY (po_item_id, event_index)
);

-- Same columns as raw_events (original text), plus the reason.
CREATE TABLE IF NOT EXISTS rejected_events (
    LIKE raw_events INCLUDING ALL,
    reject_reason TEXT NOT NULL
);

TRUNCATE clean_events, rejected_events;

-- One bad event is enough to reject the whole order item.
CREATE TEMP TABLE bad_items ON COMMIT DROP AS
SELECT case_concept_name,
       concat_ws(' and ',
           CASE WHEN bool_or(event_time_timestamp::timestamptz <  '2018-01-01T00:00:00Z') THEN 'event before 2018' END,
           CASE WHEN bool_or(event_time_timestamp::timestamptz >= '2020-01-01T00:00:00Z') THEN 'event in 2020 or later' END
       ) AS reject_reason
FROM raw_events
WHERE event_time_timestamp::timestamptz <  '2018-01-01T00:00:00Z'
   OR event_time_timestamp::timestamptz >= '2020-01-01T00:00:00Z'
GROUP BY case_concept_name;

INSERT INTO rejected_events
SELECT r.*, b.reject_reason
FROM raw_events r
JOIN bad_items b USING (case_concept_name);

INSERT INTO clean_events
SELECT r.case_concept_name,
       r.case_purchasing_document,
       r.case_item,
       r.case_item_type,
       r.case_item_category,
       r.case_document_type,
       r.case_purch_doc_category_name,
       r.case_company,
       r.case_source,
       r.case_vendor,
       r.case_name,
       r.case_spend_classification_text,
       r.case_spend_area_text,
       r.case_sub_spend_area_text,
       r.case_gr_based_inv_verif::boolean,
       r.case_goods_receipt::boolean,
       r.event_index,
       r.event_concept_name,
       r.event_time_timestamp::timestamptz AT TIME ZONE 'UTC',
       r.event_user,                              -- org:resource is always the same (checked)
       r.event_cumulative_net_worth_eur::numeric
FROM raw_events r
WHERE NOT EXISTS (SELECT 1 FROM bad_items b WHERE b.case_concept_name = r.case_concept_name);
