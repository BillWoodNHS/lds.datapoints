-- Status resolution worked examples (docs/design/status-endings.md, sections 3 and 5): smoking
-- (S1 to S3), CKD (K1 to K4), death, pregnancy and expiry. For every (data point, patient) in the
-- expected seed, the canonical periods of every version built must match it exactly: UAT builds
-- several versions of some ids (renal.ckd_register.gp and renal.ckd_stage.gp v1 and v2), so each
-- row names its version. Empty = pass.
{% set cols = "data_point_id, definition_version, entity_key, status_value, presumed_start, presumed_end, end_reason, has_quality_flags" %}
with expected as (
  select {{ cols }} from {{ ref('expected_status_resolution') }}
),

actual as (
  select {{ cols }}
  from {{ ref('dp_canonical_status_uat') }} as c
  where exists (
    select 1 from expected as e where e.data_point_id = c.data_point_id and e.entity_key = c.entity_key
  )
),

a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)

select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
