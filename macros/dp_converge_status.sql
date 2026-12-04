{#
  Convergence of status data points of the SAME concept evidenced by different sources.

  Rules (n = number of components that must be active at the same time):
    any_of : n = 1                  union of the components' periods
    all_of : n = number of components   only where every component evidences the status
    min_n  : n = min_n              only where at least n components evidence the status

  Method (all SQL is portable across DuckDB and Snowflake):
    1. merge each component's own overlapping periods, so a component counts once
    2. sweep the period boundaries per entity to find where >= n components are active
    3. merge the qualifying stretches into output periods
    4. attach dates, end reason and lineage from the component periods that overlap each output period

  Lineage of a converged row references COMPONENT POINTS, not raw source records:
    any_of          one evidence set per contributing component period (alternatives)
    all_of / min_n  a single evidence set holding every contributing component (a conjunction)
  Each item is {"ref": "<component id>", "keys": ["<component data_point_key>", ...]}; the keys resolve
  to source records through the components' own lineage.

  This macro is called from SQL that dpengine GENERATES from the convergence manifest. Do not call it by hand.
#}
{% macro dp_converge_status(definition_id, definition_version, components, rule, min_n, status_group, status_value) %}
{%- set needed = (components | length) if rule == 'all_of' else (min_n if rule == 'min_n' else 1) -%}
with src as (
  {% for c in components -%}
  select
    '{{ c.id }}' as component_id,
    entity_type, entity_key, data_point_key,
    clinically_first_dated, recorded_date, lds_first_seen,
    presumed_start, presumed_end, end_reason,
    case when has_quality_flags then 1 else 0 end as flagged,
    coalesce(presumed_end, {{ dp_far() }}) as eff_end
  from {{ ref(c.model) }}
  {{ 'union all' if not loop.last }}
  {% endfor %}
),

-- 1. merge each component's own overlapping periods
c_prev as (
  select *, max(eff_end) over (
    partition by component_id, entity_type, entity_key
    order by presumed_start, eff_end
    rows between unbounded preceding and 1 preceding) as prev_end
  from src
),
c_flag as (
  select *, case
    when prev_end is null then 1
    when prev_end = {{ dp_far() }} then 0
    when presumed_start > cast({{ dbt.dateadd('day', 1, 'prev_end') }} as date) then 1
    else 0 end as is_new
  from c_prev
),
c_grp as (
  select *, sum(is_new) over (
    partition by component_id, entity_type, entity_key
    order by presumed_start, eff_end
    rows between unbounded preceding and current row) as grp
  from c_flag
),
c_end as (
  select *, max(eff_end) over (partition by component_id, entity_type, entity_key, grp) as grp_end
  from c_grp
),
comp as (
  select
    component_id, entity_type, entity_key, grp,
    min(presumed_start) as s,
    max(eff_end) as e,
    min(clinically_first_dated) as clinically_first_dated,
    min(recorded_date) as recorded_date,
    min(lds_first_seen) as lds_first_seen,
    max(case when eff_end = grp_end then end_reason end) as end_reason,
    max(flagged) as flagged,
    {{ dbt.listagg('data_point_key', "'\",\"'") }} as point_keys
  from c_end
  group by component_id, entity_type, entity_key, grp
),

-- 2. sweep period boundaries
events as (
  select entity_type, entity_key, s as ev_date, 1 as delta from comp
  union all
  select entity_type, entity_key, cast({{ dbt.dateadd('day', 1, 'e') }} as date) as ev_date, -1 as delta
  from comp where e < {{ dp_far() }}
),
daily as (
  select entity_type, entity_key, ev_date, sum(delta) as delta
  from events group by entity_type, entity_key, ev_date
),
running as (
  select *,
    sum(delta) over (partition by entity_type, entity_key order by ev_date
      rows between unbounded preceding and current row) as active,
    lead(ev_date) over (partition by entity_type, entity_key order by ev_date) as next_date
  from daily
),

-- 3. merge qualifying stretches
q as (
  select *, case when active >= {{ needed }} then 1 else 0 end as qual from running
),
q_prev as (
  select *, lag(qual) over (partition by entity_type, entity_key order by ev_date) as prev_qual from q
),
q_grp as (
  select *, sum(case when prev_qual is null or prev_qual <> qual then 1 else 0 end) over (
    partition by entity_type, entity_key order by ev_date
    rows between unbounded preceding and current row) as qgrp
  from q_prev
),
out_iv as (
  select
    entity_type, entity_key, qgrp,
    min(ev_date) as out_start,
    case when count(*) = count(next_date)
         then cast({{ dbt.dateadd('day', -1, 'max(next_date)') }} as date)
         else null end as out_end
  from q_grp
  where qual = 1
  group by entity_type, entity_key, qgrp
),

-- 4. attach attributes and lineage
joined as (
  select
    o.entity_type, o.entity_key, o.out_start, o.out_end,
    c.component_id, c.e as comp_end, c.point_keys,
    c.clinically_first_dated, c.recorded_date, c.lds_first_seen, c.end_reason, c.flagged
  from out_iv o
  join comp c
    on c.entity_type = o.entity_type
   and c.entity_key = o.entity_key
   and c.s <= coalesce(o.out_end, {{ dp_far() }})
   and c.e >= o.out_start
)

select
  {{ dp_key("'" ~ definition_id ~ "'", 'entity_key', "cast(out_start as varchar)") }} as data_point_key,
  '{{ definition_id }}' as data_point_id,
  {{ definition_version }} as definition_version,
  entity_type,
  entity_key,
  'converged' as derivation,
  cast(null as double) as confidence,
  {% if rule == 'any_of' -%}
  '[' || {{ dbt.listagg("'[{\"ref\":\"' || component_id || '\",\"keys\":[\"' || point_keys || '\"]}]'", "','") }} || ']'
  {%- else -%}
  '[[' || {{ dbt.listagg("'{\"ref\":\"' || component_id || '\",\"keys\":[\"' || point_keys || '\"]}'", "','") }} || ']]'
  {%- endif %} as lineage_evidence,
  min(lds_first_seen) as lds_first_seen,
  '{{ status_group }}' as status_group,
  '{{ status_value }}' as status_value,
  min(clinically_first_dated) as clinically_first_dated,
  min(recorded_date) as recorded_date,
  out_start as presumed_start,
  out_end as presumed_end,
  case when out_end is not null then max(case when comp_end = out_end then end_reason end) end as end_reason,
  max(flagged) = 1 as has_quality_flags
from joined
group by entity_type, entity_key, out_start, out_end
{% endmacro %}
