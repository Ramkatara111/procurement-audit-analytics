-- We keep only one of these two columns, so they must be identical.
SELECT case_concept_name, event_index FROM {{ source('raw', 'raw_events') }}
WHERE event_user IS DISTINCT FROM event_org_resource
