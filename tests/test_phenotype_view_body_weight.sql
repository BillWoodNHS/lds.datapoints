-- Stage F2 worked example (docs/design/phenotype-views.md, R48, R58): the subscriber's own view of
-- clinical.body_weight in dp_phenotypes_uat. Only v2 (the UAT version) is in it, so no row appears
-- twice; is_converted_from_imperial is a typed column. p3 left NEL on 2023-06-30 for SEL: NEL sees
-- the weight from before the move only, SEL sees both. Keys are remapped per subscriber.
{% set cols = "entity_key, measured_at, original_value, original_unit, std_value, is_converted_from_imperial" %}
with actual as (
  select entity_key, measured_at, original_value, original_unit, round(std_value, 2) as std_value,
         is_converted_from_imperial
  from {{ ref('dp_clinical_body_weight_uat') }}
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key, measured_at, original_value,
         original_unit, std_value, is_converted_from_imperial
  from {{ ref('expected_body_weight_view') }} e
  cross join (select distinct key_set from {{ ref('dp_subscribers') }} where subscriber_id = {{ dp_current_subscriber() }}) k
  where e.subscriber_id = {{ dp_current_subscriber() }}
),
versions as (
  select distinct definition_version from {{ ref('dp_clinical_body_weight_uat') }} where definition_version <> 2
),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, entity_key from a_minus_e
union all
select 'missing' as problem, entity_key from e_minus_a
union all
select 'version other than 2' as problem, cast(definition_version as varchar) from versions
