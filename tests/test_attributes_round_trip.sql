-- Stage F1 worked example (docs/design/phenotype-views.md, R46): clinical.body_weight v2 declares
-- is_converted_from_imperial. The UAT canonical table packs it into `attributes`; dp_attr() reads it
-- back with its declared type. p4's 176 lb is converted (79.83 kg); p1 and p5 were weighed in kg.
-- v1 declares no attributes, so its rows carry a null `attributes`.
{% set cols = "entity_key, original_value, original_unit, std_value, is_converted_from_imperial" %}
with actual as (
  select
    entity_key,
    original_value,
    original_unit,
    round(std_value, 2) as std_value,
    {{ dp_attr('attributes', 'is_converted_from_imperial', 'boolean') }} as is_converted_from_imperial
  from {{ ref('dp_canonical_measurement_uat') }}
  where data_point_id = 'clinical.body_weight' and definition_version = 2
),
expected as (select {{ cols }} from {{ ref('expected_body_weight_attributes') }}),
v1_with_attributes as (
  select data_point_key from {{ ref('dp_canonical_measurement_uat') }}
  where data_point_id = 'clinical.body_weight' and definition_version = 1 and attributes is not null
),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, entity_key from a_minus_e
union all
select 'missing' as problem, entity_key from e_minus_a
union all
select 'v1 has attributes' as problem, data_point_key from v1_with_attributes
