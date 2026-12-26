SELECT po_item_id, event_time_utc FROM {{ ref('clean_events') }}
WHERE event_time_utc < '2018-01-01' OR event_time_utc >= '2020-01-01'
