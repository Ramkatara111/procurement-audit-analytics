-- All events of the good items, with short names and correct types.
{{ config(indexes=[{'columns': ['po_item_id', 'event_index'], 'unique': true}]) }}

SELECT r.case_concept_name                AS po_item_id,   -- purchase order number + item number
       r.case_purchasing_document         AS po_number,
       r.case_item                        AS item_number,  -- text, so '00001' keeps its zeros
       r.case_item_type                   AS item_type,
       r.case_item_category               AS item_category,
       r.case_document_type               AS document_type,
       r.case_purch_doc_category_name     AS document_category,
       r.case_company                     AS company,
       r.case_source                      AS source_system,
       r.case_vendor                      AS vendor_id,
       r.case_name                        AS vendor_name,
       r.case_spend_classification_text   AS spend_classification,  -- empty in the source for some items
       r.case_spend_area_text             AS spend_area,
       r.case_sub_spend_area_text         AS sub_spend_area,
       r.case_gr_based_inv_verif::boolean AS gr_based_invoice,
       r.case_goods_receipt::boolean      AS goods_receipt_expected,
       r.event_index,
       r.event_concept_name               AS activity,
       -- UTC, no time zone attached, so it never shifts
       r.event_time_timestamp::timestamptz AT TIME ZONE 'UTC' AS event_time_utc,
       r.event_user                       AS user_id,       -- org:resource is always the same (tested)
       r.event_cumulative_net_worth_eur::numeric AS net_worth_eur  -- anonymised value, not real euros
FROM {{ source('raw', 'raw_events') }} r
WHERE NOT EXISTS (SELECT 1 FROM {{ ref('bad_items') }} b WHERE b.case_concept_name = r.case_concept_name)
