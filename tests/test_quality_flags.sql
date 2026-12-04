-- Every data-quality flag status resolution raises, and no other (status-endings.md, section 3.8).
-- Empty = pass.
{% set cols = "data_point_id, entity_key, asserted_date, rule, action" %}
with actual as (select {{ cols }} from {{ ref('dp_quality_flags') }}),
expected as (select {{ cols }} from {{ ref('expected_quality_flags') }}),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
