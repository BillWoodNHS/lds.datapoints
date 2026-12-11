-- Stage F4: the A&E periods each subscriber sees (seeds/expected/expected_ae_presented.csv), with
-- departure closure and key remap. p2 left NEL on 2022-12-31: NEL's period ends at 2023-01-01
-- (departure_closed). SEL, which p2 joined the next day, sees the whole period: the visibility bound
-- limits a subscriber to points up to the end of its relationship, not from its start. p3 attended
-- after leaving NEL: only SEL sees it.
{% set cols = "entity_key, valid_from, valid_to, tally_value, departure_closed" %}
with actual as (
  select {{ cols }} from {{ ref('dp_accounting') }} where data_point_id = 'urgent_care.ae_attendances_12m'
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key, valid_from, valid_to, tally_value,
    departure_closed
  from {{ ref('expected_ae_presented') }} e
  cross join (select distinct key_set from {{ ref('dp_subscribers') }} where subscriber_id = {{ dp_current_subscriber() }}) k
  where e.subscriber_id = {{ dp_current_subscriber() }}
),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
