-- Warehouse size classes (macros/dp_compute.sql): every model with a class resolves to it. The worked
-- example urgent_care.ae_attendances_12m declares compute: s, and the models dpengine generates from it
-- carry the same class. With no DP_WAREHOUSE_* set (CI) a class names no warehouse, and on DuckDB (as
-- on the pr target) there is no switch at all. The switch itself runs on Snowflake only:
-- docs/known-gaps.md.
{%- set rows = [] -%}
{%- if execute -%}
  {%- for n in graph.nodes.values() if n.resource_type == 'model' -%}
    {%- set cls = dp_compute_class(n) -%}
    {%- if cls -%}{%- do rows.append([n.name, cls, dp_compute_warehouse(cls) or 'none', dp_compute_switch(n) or 'none']) -%}{%- endif -%}
  {%- endfor -%}
{%- endif %}
with actual as (
  {%- for r in rows %}
  select '{{ r[0] }}' as model_name, '{{ r[1] }}' as compute_class, '{{ r[2] }}' as warehouse, '{{ r[3] }}' as switch_to
  {%- if not loop.last %} union all{% endif %}
  {%- endfor %}
  {%- if rows | length == 0 %}
  select cast(null as varchar) as model_name, cast(null as varchar) as compute_class, cast(null as varchar) as warehouse,
    cast(null as varchar) as switch_to where 1 = 0
  {%- endif %}
),
expected as (
  select 'urgent_care_ae_attendances_12m' as model_name, 's' as compute_class, 'none' as warehouse, 'none' as switch_to
  union all
  select 'urgent_care_ae_attendances_12m__periods', 's', 'none', 'none'
  union all
  -- v2 (draft, incremental) copies v1's class to its model, event store and periods
  select 'urgent_care_ae_attendances_12m_v2', 's', 'none', 'none'
  union all
  select 'urgent_care_ae_attendances_12m_v2__events', 's', 'none', 'none'
  union all
  select 'urgent_care_ae_attendances_12m_v2__periods_build', 's', 'none', 'none'
)
select 'unexpected' as problem, * from (select * from actual except select * from expected) a
union all
select 'missing' as problem, * from (select * from expected except select * from actual) b
