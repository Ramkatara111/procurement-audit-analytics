-- clean + rejected must equal raw, and the fact table must contain every clean item and event.
WITH n AS (
    SELECT (SELECT count(*) FROM {{ source('raw', 'raw_events') }})                        AS raw_events,
           (SELECT count(*) FROM {{ source('raw', 'raw_events') }} WHERE event_index = 1)  AS raw_items,
           (SELECT count(*) FROM {{ ref('clean_events') }})                                AS clean_events,
           (SELECT count(*) FROM {{ ref('rejected_events') }})                             AS rejected_events,
           (SELECT count(*) FROM {{ ref('bad_items') }})                                   AS rejected_items,
           (SELECT count(*) FROM {{ ref('fact_po_item') }})                                AS fact_items,
           (SELECT coalesce(sum(event_count), 0) FROM {{ ref('fact_po_item') }})           AS fact_events
)
SELECT * FROM n
WHERE raw_events <> clean_events + rejected_events
   OR raw_items  <> fact_items + rejected_items
   OR fact_events <> clean_events
