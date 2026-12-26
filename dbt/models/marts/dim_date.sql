-- Every day of 2018 and 2019, also days without events, so charts have no gaps.
{{ config(indexes=[{'columns': ['date_day'], 'unique': true}]) }}

SELECT d::date                             AS date_day,
       extract(year    FROM d)::integer    AS year,
       extract(quarter FROM d)::integer    AS quarter,
       extract(month   FROM d)::integer    AS month,
       date_trunc('month', d)::date        AS month_start,  -- sorts months correctly in a chart
       extract(isodow  FROM d)::integer    AS weekday,      -- 1 = Monday ... 7 = Sunday
       extract(isodow  FROM d) >= 6        AS is_weekend
FROM generate_series(TIMESTAMP '2018-01-01', TIMESTAMP '2019-12-31', INTERVAL '1 day') AS d
