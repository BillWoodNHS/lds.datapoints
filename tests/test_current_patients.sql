-- Stage F5, R49: current patients are in the commissioner's sphere at the as-of date (2026-12-01) and
-- alive by then. p2, p3 and p25 left NEL before it; p26 is still registered with A001 (NEL) but died on
-- 2025-05-10 (demographics.deceased), so is current for no one. p35 lives in an LSOA the reference
-- mapping puts in SEL, but PDS gives NCL as the commissioner: residence follows PDS (R83).
with actual as (
  select entity_key, commissioner_id from {{ ref('dp_canonical_current_patients') }}
),
expected as (
  select entity_key, commissioner_id from {{ ref('expected_current_patients') }}
)
select 'unexpected' as problem, * from (select * from actual except select * from expected) a
union all
select 'missing' as problem, * from (select * from expected except select * from actual) e
union all
select 'p26 is no longer in the sphere, so this test no longer shows death excluding anyone', 'p26', 'NEL'
where not exists (
  select 1 from {{ ref('dp_entitlement_timeline') }}
  where entity_key = 'p26' and commissioner_id = 'NEL' and end_date is null
)
