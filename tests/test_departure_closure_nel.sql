-- For subscriber nel: presented diabetes register periods, with departure closure and key remap. Skipped for other subscribers.
{% set cols = "entity_key, presumed_start, presumed_end, end_reason" %}
{% if var('dp_subscriber') == 'nel' %}
with actual as (
  select {{ cols }} from {{ ref('dp_status') }} where data_point_id = 'qof.diabetes.register'
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key, presumed_start, presumed_end, end_reason
  from {{ ref('expected_nel_register_presented') }} e
  cross join (select distinct key_set from {{ ref('dp_subscribers') }} where subscriber_id = 'nel') k
),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
{% else %}
select 'skipped' as problem, null as entity_key, null as presumed_start, null as presumed_end, null as end_reason where 1 = 0
{% endif %}
