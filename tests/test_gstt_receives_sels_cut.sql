-- R35, R39: GSTT receives the same cut as SEL ICB and, while both are in one key set, the same keys.
-- Phenotypes either has opted out of are left aside. Runs whichever subscriber the build is for.
{% set cols = "data_point_id, entity_key, presumed_start, presumed_end, end_reason" %}
with excluded as (
  select data_point_id from {{ ref('dp_subscription_optouts') }} where subscriber_id in ('sel', 'gstt')
),
sel as (
  select {{ cols }} from ({{ dp_present('status', 'prod', "'sel'") }}) x
  where data_point_id not in (select data_point_id from excluded)
),
gstt as (
  select {{ cols }} from ({{ dp_present('status', 'prod', "'gstt'") }}) x
  where data_point_id not in (select data_point_id from excluded)
)
select 'only sel' as problem, * from (select * from sel except select * from gstt) a
union all
select 'only gstt' as problem, * from (select * from gstt except select * from sel) b
union all
select 'nothing to compare' as problem, null, null, null, null, null where not exists (select 1 from sel)
