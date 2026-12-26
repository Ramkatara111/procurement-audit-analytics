-- All events of the bad items: the original text, plus the reason.
SELECT r.*, b.reject_reason
FROM {{ source('raw', 'raw_events') }} r
JOIN {{ ref('bad_items') }} b USING (case_concept_name)
