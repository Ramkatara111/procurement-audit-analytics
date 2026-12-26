-- Order items with a wrong date. One bad event is enough to reject the whole item.
SELECT case_concept_name,
       concat_ws(' and ',
           CASE WHEN bool_or(event_time_timestamp::timestamptz <  '2018-01-01T00:00:00Z') THEN 'event before 2018' END,
           CASE WHEN bool_or(event_time_timestamp::timestamptz >= '2020-01-01T00:00:00Z') THEN 'event in 2020 or later' END
       ) AS reject_reason
FROM {{ source('raw', 'raw_events') }}
WHERE event_time_timestamp::timestamptz <  '2018-01-01T00:00:00Z'
   OR event_time_timestamp::timestamptz >= '2020-01-01T00:00:00Z'
GROUP BY case_concept_name
