-- Snowflake check for OQ51: does the use filter in macros/dp_present.sql compile on Snowflake?
--
-- dp_present keeps a row when the subscriber is not filtered by use, OR when dp_use_filter has a
-- matching row. The second test is a correlated EXISTS inside an OR. DuckDB accepts that.
-- Snowflake has rejected some correlated subqueries in a disjunction ("Unsupported subquery type
-- cannot be evaluated"). This script reproduces the pattern with inline data, so it needs no tables,
-- no grants and no patient data: run it in any Snowflake worksheet.
--
-- Expected: both queries return the same three rows (s1/a/1, s2/a/1, s2/b/1).
--   Query 1 runs:            dp_present can stay as it is. Close OQ51.
--   Query 1 fails, 2 runs:   rewrite dp_present with the left join of query 2.
-- engine/tests/test_snowflake_checks.py runs this file on DuckDB so it stays valid.

-- Query 1: the pattern dp_present uses today (correlated EXISTS inside OR)
with sub as (
    select * from (values ('s1', true), ('s2', false)) as t (subscriber_id, is_filtered_by_use)
),

canon as (
    select * from (values ('a', 1), ('b', 1)) as t (data_point_id, definition_version)
),

use_filter as (
    select * from (values ('s1', 'a', 1)) as t (subscriber_id, data_point_id, definition_version)
)

select
    sub.subscriber_id,
    c.data_point_id,
    c.definition_version
from canon as c
cross join sub
where (
    not sub.is_filtered_by_use
    or exists (
        select 1 from use_filter as f
        where
            f.subscriber_id = sub.subscriber_id
            and f.data_point_id = c.data_point_id
            and f.definition_version = c.definition_version
    )
)
order by 1, 2, 3;

-- Query 2: the alternative, a left join on the distinct filter rows
with sub as (
    select * from (values ('s1', true), ('s2', false)) as t (subscriber_id, is_filtered_by_use)
),

canon as (
    select * from (values ('a', 1), ('b', 1)) as t (data_point_id, definition_version)
),

use_filter as (
    select * from (values ('s1', 'a', 1)) as t (subscriber_id, data_point_id, definition_version)
),

allowed as (
    select distinct
        subscriber_id,
        data_point_id,
        definition_version
    from use_filter
)

select
    sub.subscriber_id,
    c.data_point_id,
    c.definition_version
from canon as c
cross join sub
left join allowed as f
    on
        sub.subscriber_id = f.subscriber_id
        and c.data_point_id = f.data_point_id
        and c.definition_version = f.definition_version
where not sub.is_filtered_by_use or f.data_point_id is not null
order by 1, 2, 3;
