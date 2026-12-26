{{ config(indexes=[{'columns': ['user_id'], 'unique': true}]) }}

SELECT DISTINCT user_id,
       CASE WHEN user_id = 'NONE'        THEN 'none'
            WHEN user_id LIKE 'batch%'   THEN 'batch'
            WHEN user_id LIKE 'user%'    THEN 'human'
       END AS user_type     -- anything else is NULL, which fails the not_null test
FROM {{ ref('clean_events') }}
