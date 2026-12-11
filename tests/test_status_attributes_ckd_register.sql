-- Stage F3 worked example (docs/design/phenotype-views.md section 4, R47, R52): the canonical
-- periods of renal.ckd_register.gp v2. Each period's derivation is that of the record that started
-- it (p1's record has no clinical date, so v2 dates it by its entry date and marks it inferred);
-- ckd_stage and recorded_on come from that record (p21's period keeps stage 3a after later stages:
-- one ckd period), resolution_code from the resolved record that ended it, null when death ended
-- it (p25) or it is open. Empty = pass.
{% set cols = "entity_key, derivation, presumed_start, presumed_end, end_reason, ckd_stage, recorded_on, resolution_code" %}
with actual as (
  select
    entity_key, derivation, presumed_start, presumed_end, end_reason,
    {{ dp_attr('attributes', 'ckd_stage', 'varchar') }} as ckd_stage,
    {{ dp_attr('attributes', 'recorded_on', 'date') }} as recorded_on,
    {{ dp_attr('attributes', 'resolution_code', 'varchar') }} as resolution_code
  from {{ ref('dp_canonical_status_uat') }}
  where data_point_id = 'renal.ckd_register.gp' and definition_version = 2
),
expected as (select {{ cols }} from {{ ref('expected_ckd_register_gp_v2') }}),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
