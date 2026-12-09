-- The provider-owned worked example (R34): gstt.diabetes.weight_recorded flags p1 and p5, on the
-- open diabetes register with a weight since joining it; p4 has a weight but is not on the register.
{% set cols = "entity_key, result_value" %}
with actual as (
  select {{ cols }} from {{ ref('dp_canonical_constellation') }} where data_point_id = 'gstt.diabetes.weight_recorded'
),
expected as (select {{ cols }} from {{ ref('expected_gstt_weight_recorded') }}),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
