-- Rows that differ between actual and expected (either direction). Empty = pass.
{% set cols = "entity_key, presumed_start, presumed_end, end_reason" %}
with actual as (select entity_key, presumed_start, presumed_end, end_reason from {{ ref('dp_canonical_status_uat') }} where data_point_id = 'qof.diabetes.register_min2'),
expected as (select * from {{ ref('expected_register_min2') }}),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
