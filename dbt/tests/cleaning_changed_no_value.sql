-- Turn the clean values back into text or numbers and compare with raw.
SELECT c.po_item_id, c.event_index
FROM {{ ref('clean_events') }} c
JOIN {{ source('raw', 'raw_events') }} r ON r.case_concept_name = c.po_item_id
                                        AND r.event_index = c.event_index
WHERE to_char(c.event_time_utc, 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') <> r.event_time_timestamp
   OR c.net_worth_eur <> r.event_cumulative_net_worth_eur::numeric
