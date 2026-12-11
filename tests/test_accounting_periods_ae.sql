-- Stage F4 (R53 to R56): the A&E attendances in the past 12 months, as periods. Every patient's
-- periods equal seeds/expected/expected_ae_attendances_periods.csv (worked example in
-- docs/design/accounting-periods.md): p1 and p4 climb as attendances arrive; p4's 2024 attendance
-- leaves its window a year later and no row (zero) follows; p6's first attendance leaves the window
-- the instant its second arrives, so the answer stays 1 and the periods merge; p7's two attendances on
-- one day make one period of 2; open periods (valid_to null) still hold at the end of the as-of date.
{% set cols = "entity_key, valid_from, valid_to, tally_value, derivation, lineage_evidence, lds_first_seen" %}
with actual as (
  select {{ cols }} from {{ ref('dp_canonical_accounting') }}
  where data_point_id = 'urgent_care.ae_attendances_12m'
),
expected as (select {{ cols }} from {{ ref('expected_ae_attendances_periods') }}),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
