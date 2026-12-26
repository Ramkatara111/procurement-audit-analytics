{{ config(indexes=[{'columns': ['vendor_id'], 'unique': true}]) }}

SELECT DISTINCT vendor_id,
       vendor_name          -- not unique: always join on vendor_id
FROM {{ ref('clean_events') }}
