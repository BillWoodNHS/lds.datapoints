-- Stage F3 worked example (docs/design/phenotype-views.md section 4, R47): renal.ckd_stage.gp v2's
-- ending_code (take end) is the code of the record that ended each stage period: the next stage's
-- (p21 progression, p24 regression; p24's ignored stage 1 record ends nothing) or the resolution's
-- (p2, p22, p23, p3); ending_recorded_at (a timestamp, take end) when that record was entered. Both
-- null when the engine ended the period (death, p25) or it is open. Empty = pass.
{% set cols = "entity_key, status_value, presumed_start, presumed_end, end_reason, ending_code, ending_recorded_at" %}
with actual as (
  select
    entity_key, status_value, presumed_start, presumed_end, end_reason,
    {{ dp_attr('attributes', 'ending_code', 'varchar') }} as ending_code,
    {{ dp_attr('attributes', 'ending_recorded_at', 'timestamp') }} as ending_recorded_at
  from {{ ref('dp_canonical_status_uat') }}
  where data_point_id = 'renal.ckd_stage.gp' and definition_version = 2
),
expected as (select {{ cols }} from {{ ref('expected_ckd_stage_gp_v2') }}),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
