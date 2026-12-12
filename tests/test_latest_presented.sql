-- Stage F5, R49, R50: dp_latest, as the subscriber built (nel or sel) sees it: one row per current
-- patient and phenotype version, the latest by type. p2 is in sel's (it joined SEL in 2023, with its
-- CKD register period ended on 2022-06-01: the latest period, open or ended) and absent from nel's
-- (departed). p26 is in nobody's (dead). sel's opt-outs (qof.diabetes.gp,
-- nel.segmentation.diabetes_frequent_ae) are absent from sel's.
{% set cols = "entity_key, data_point_id, definition_version, data_point_type, value_kind, value, value_number, value_unit, valid_from, valid_to" %}
with actual as (
  select entity_key, data_point_id, definition_version, data_point_type, value_kind, value,
         round(value_number, 6) as value_number, value_unit,
         cast(valid_from as date) as valid_from, cast(valid_to as date) as valid_to
  from {{ ref('dp_latest') }}
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key, data_point_id, definition_version,
         data_point_type, value_kind, value, value_number, value_unit, valid_from, valid_to
  from {{ ref('expected_latest_presented') }} e
  cross join (select distinct key_set from {{ ref('dp_subscribers') }} where subscriber_id = {{ dp_current_subscriber() }}) k
  where e.subscriber_id = {{ dp_current_subscriber() }}
)
select 'unexpected' as problem, * from (select {{ cols }} from actual except select {{ cols }} from expected) a
union all
select 'missing' as problem, * from (select {{ cols }} from expected except select {{ cols }} from actual) e
