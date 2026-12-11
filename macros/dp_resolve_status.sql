{#
  Status resolution: from evidence (assertions) to periods. docs/design/status-endings.md.

  dp_resolve_status_steps() turns the assertions of one data point (an assertion-mode status
  definition, or the components of a pooled convergence, in rank order) into one row per event:

    1. platform rules: an assertion with no date, a value outside the group, a date after the
       entity's death, or a date after the record was loaded is ignored and flagged;
    2. same-day ties: one assertion per entity and date wins, by source rank, then the later recorded
       date, then the group's value order; the others stay in the winner's lineage ('outranked');
    3. end events: terminal values, the starts of `ended_by` points and death; on one date the reason
       earliest in the point's end precedence wins;
    4. a state machine per entity (a recursive CTE, one step per event, in date order; on a date, the
       assertion before the end event):
         - expiry is checked first: a period whose expiry date is before the event ends on that date;
         - transition rules (remap, ignore, accept) compare the assertion with the last applied value,
           and max_regression with the open period;
         - a source with can_reopen = false may not start a period once the entity has history;
         - a new value ends the open period the day before (progression / regression in an ordered
           group, contested_or_countermanded otherwise) and starts a new one;
         - an end event ends the open period on its date.

  dp_status_periods() reads the steps and writes the status contract: one row per period, with
  lineage from every assertion that supports it, expiry at the as-of date, and has_quality_flags.

  Both macros are called from SQL that dpengine GENERATES. Do not call them by hand.
  Depth: the recursion takes one step per event per entity. Snowflake limits recursion depth
  (MAX_RECURSIONS); tests/test_status_event_depth.sql fails before that limit is reached.
#}

{% macro dp__in(values) -%}
  {%- for v in values %}'{{ v }}'{{ ', ' if not loop.last }}{% endfor -%}
{%- endmacro %}

{% macro dp__ord(expr, values) -%}
  case {{ expr }}{% for v in values %} when '{{ v }}' then {{ loop.index }}{% endfor %} end
{%- endmacro %}

{% macro dp_resolve_status_steps(definition_id, inputs, group, enders, death_model, precedence, expiry, strategy='recursive') %}
{%- if strategy not in ('recursive', 'collapsed', 'single_pass') -%}
  {{ exceptions.raise_compiler_error('dp_resolve_status_steps: unknown strategy ' ~ strategy) }}
{%- endif -%}
{%- set vals = group['values'] -%}
{%- set terms = group['terminal_values'] -%}
{%- set as_of = "cast('" ~ var('dp_as_of_date') ~ "' as date)" -%}

{#- the state machine's expressions, over s (state before) and e (event) -#}
{%- if expiry -%}
  {%- set anchor = 's.cur_start' if expiry['from'] == 'start' else 's.cur_last' -%}
  {%- set exp_date = "(case when s.cur_value is not null then cast(" ~ dbt.dateadd('day', expiry['days'], anchor) ~ " as date) end)" -%}
  {%- set expired = "(" ~ exp_date ~ " is not null and " ~ exp_date ~ " < e.ev_date)" -%}
{%- else -%}
  {%- set exp_date = "cast(null as date)" -%}
  {%- set expired = "(1 = 0)" -%}
{%- endif -%}
{%- set open = "(s.cur_value is not null and not " ~ expired ~ ")" -%}
{%- set is_assert = "(e.kind_order = 0)" -%}
{%- set same = "(s.prev_value is null or s.prev_value = e.raw_value)" -%}

{%- set conds = [] -%}
{%- for t in group['transitions'] -%}
  {%- do conds.append({
    'when': "(s.prev_value in (" ~ dp__in(t['from']) ~ ") and e.raw_value = '" ~ t['to'] ~ "')",
    'action': t['action'], 'as': t['as']}) -%}
{%- endfor -%}
{%- set mr = group['max_regression'] -%}
{%- if mr -%}
  {%- set mr_when = "(" ~ open ~ " and " ~ dp__ord('s.cur_value', vals) ~ " - " ~ dp__ord('e.raw_value', vals)
      ~ " >= " ~ mr['steps'] ~ " and e.ev_date <= cast(" ~ dbt.dateadd('day', mr['within_days'], 's.cur_last') ~ " as date))" -%}
{%- endif -%}

{%- set act -%}
  (case
    when {{ same }} then 'accept'
    {%- for c in conds %}
    when {{ c['when'] }} then '{{ c['action'] }}'
    {%- endfor %}
    {%- if mr %}
    when {{ mr_when }} then 'ignore'
    {%- endif %}
    else '{{ group['unlisted'] }}'
  end)
{%- endset -%}
{%- set rule -%}
  (case
    when {{ same }} then cast(null as varchar)
    {%- for c in conds %}
    when {{ c['when'] }} then 'transition ' || s.prev_value || '->' || e.raw_value
    {%- endfor %}
    {%- if mr %}
    when {{ mr_when }} then 'max_regression'
    {%- endif %}
    {%- if group['unlisted'] == 'ignore' %}
    else 'unlisted_transition'
    {%- endif %}
  end)
{%- endset -%}
{%- set remaps = conds | selectattr('action', 'equalto', 'remap') | list -%}
{%- set remap_to -%}
  {%- if remaps -%}
  (case
    {%- for c in remaps %}
    when {{ c['when'] }} then '{{ c['as'] }}'
    {%- endfor %}
    else e.raw_value
  end)
  {%- else -%}
  e.raw_value
  {%- endif -%}
{%- endset -%}
{%- set eff = "(case when " ~ act ~ " = 'remap' then " ~ remap_to ~ " else e.raw_value end)" -%}
{%- set blocked = "(not " ~ open ~ " and s.has_history = 1 and e.can_reopen = 0)" -%}
{%- set applied = "(" ~ is_assert ~ " and " ~ act ~ " <> 'ignore' and not " ~ blocked ~ ")" -%}
{%- set opens = "(" ~ applied ~ " and (not " ~ open ~ " or " ~ eff ~ " <> s.cur_value))" -%}
{%- set changes = "(" ~ applied ~ " and " ~ open ~ " and " ~ eff ~ " <> s.cur_value)" -%}
{%- set ends_open = "(e.kind_order = 1 and " ~ open ~ ")" -%}
{%- if group['ordered'] -%}
  {%- set change_reason = "(case when " ~ dp__ord(eff, vals) ~ " > " ~ dp__ord('s.cur_value', vals) ~ " then 'progression' else 'regression' end)" -%}
{%- else -%}
  {%- set change_reason = "'contested_or_countermanded'" -%}
{%- endif -%}
{#- the single pass sees the previous event's value as the open value -#}
{%- if group['ordered'] -%}
  {%- set sp_change_reason = "(case when " ~ dp__ord('raw_value', vals) ~ " > " ~ dp__ord('prev_raw', vals) ~ " then 'progression' else 'regression' end)" -%}
{%- else -%}
  {%- set sp_change_reason = "'contested_or_countermanded'" -%}
{%- endif -%}
{%- set remap_targets = [] -%}
{%- for t in group['transitions'] if t['action'] == 'remap' and t['to'] not in remap_targets -%}
  {%- do remap_targets.append(t['to']) -%}
{%- endfor -%}

with {{ 'recursive' if strategy != 'single_pass' }}
a0 as (
  {%- for i in inputs %}
  select
    cast('{{ i.id }}' as varchar) as source_id,
    cast({{ loop.index }} as integer) as source_rank,
    cast({{ 1 if i.can_reopen else 0 }} as integer) as can_reopen,
    entity_type,
    entity_key,
    status_value as raw_value,
    presumed_start as asserted_date,
    recorded_date,
    lds_first_seen,
    lineage_evidence
  from {{ ref(i.model) }}
  {{ 'union all' if not loop.last }}
  {%- endfor %}
),

death as (
  {%- if death_model %}
  select entity_type, entity_key, min(presumed_start) as death_date
  from {{ ref(death_model) }}
  group by entity_type, entity_key
  {%- else %}
  select cast(null as varchar) as entity_type, cast(null as varchar) as entity_key, cast(null as date) as death_date
  where 1 = 0
  {%- endif %}
),

-- 1. platform rules
a1 as (
  select
    a0.*,
    case
      when a0.asserted_date is null then 'no_date'
      when a0.raw_value is null or a0.raw_value not in ({{ dp__in(vals + terms) }}) then 'unknown_value'
      when dt.death_date is not null and a0.asserted_date > dt.death_date then 'after_death'
      when a0.asserted_date > cast(a0.lds_first_seen as date) then 'dated_after_load'
    end as platform_rule,
    {%- if terms %}
    case when a0.raw_value in ({{ dp__in(terms) }}) then 1 else 0 end as is_terminal
    {%- else %}
    0 as is_terminal
    {%- endif %}
  from a0
  left join death as dt on dt.entity_type = a0.entity_type and dt.entity_key = a0.entity_key
),

-- 2. one assertion per entity and date
ranked as (
  select
    a1.*,
    row_number() over (
      partition by entity_type, entity_key, asserted_date
      order by source_rank, coalesce(recorded_date, cast('1900-01-01' as date)) desc,
        {{ dp__ord('raw_value', vals) }}, lineage_evidence
    ) as day_rank
  from a1
  where platform_rule is null and is_terminal = 0
),

entities as (
  select distinct entity_type, entity_key from a1 where platform_rule is null
),

-- 3. end events, one per entity and date by precedence
ends0 as (
  select entity_type, entity_key, asserted_date as end_date, 'terminating_clinical_event' as reason
  from a1
  where platform_rule is null and is_terminal = 1
  {%- for x in enders %}
  union all
  select entity_type, entity_key, presumed_start, '{{ x.reason }}' from {{ ref(x.model) }}
  where presumed_start is not null
  {%- endfor %}
  union all
  select entity_type, entity_key, death_date, 'entity_terminated' from death
),

ends as (
  select entity_type, entity_key, end_date, reason
  from (
    select
      ends0.*,
      row_number() over (
        partition by ends0.entity_type, ends0.entity_key, ends0.end_date order by {{ dp__ord('ends0.reason', precedence) }}
      ) as rn
    from ends0
    inner join entities as n on n.entity_type = ends0.entity_type and n.entity_key = ends0.entity_key
  ) as x
  where rn = 1
),

ev0 as (
  select
    entity_type, entity_key, asserted_date as ev_date, 0 as kind_order, raw_value, source_id, source_rank,
    can_reopen, cast(null as varchar) as end_reason, recorded_date, lds_first_seen, lineage_evidence
  from ranked
  where day_rank = 1
  union all
  select
    entity_type, entity_key, end_date, 1, cast(null as varchar), cast(null as varchar), cast(null as integer),
    cast(null as integer), reason, cast(null as date), cast(null as timestamp), cast(null as varchar)
  from ends
),

ev as (
  select
    ev0.*,
    cast(row_number() over (partition by entity_type, entity_key order by ev_date, kind_order) as integer) as seq
  from ev0
),

{%- if strategy == 'single_pass' %}
-- 4. no transition rules, every source may reopen, no expiry from the start: the state before an
--    event is the event before it, so one pass of window functions gives what the recursion would
sp0 as (
  select
    ev.*,
    lag(kind_order) over (partition by entity_type, entity_key order by seq) as prev_kind,
    lag(ev_date) over (partition by entity_type, entity_key order by seq) as prev_date,
    lag(raw_value) over (partition by entity_type, entity_key order by seq) as prev_raw
  from ev
),

sp1 as (
  select
    sp0.*,
    {%- if expiry %}
    case when prev_kind = 0 then cast({{ dbt.dateadd('day', expiry['days'], 'prev_date') }} as date) end as exp_date,
    {%- else %}
    cast(null as date) as exp_date,
    {%- endif %}
    case when prev_kind = 0 then 1 else 0 end as was_open
  from sp0
),

sp2 as (
  select
    sp1.*,
    case when exp_date is not null and exp_date < ev_date then 1 else 0 end as is_expired,
    case when was_open = 1 and not (exp_date is not null and exp_date < ev_date) then 1 else 0 end as is_open
  from sp1
),

sp3 as (
  select
    sp2.*,
    case when kind_order = 0 and (is_open = 0 or raw_value <> prev_raw) then 1 else 0 end as opens,
    case when kind_order = 0 and is_open = 1 and raw_value <> prev_raw then 1 else 0 end as changes,
    case when kind_order = 1 and is_open = 1 then 1 else 0 end as ends_open
  from sp2
),

sp4 as (
  select
    sp3.*,
    cast(sum(opens) over (
      partition by entity_type, entity_key order by seq rows between unbounded preceding and current row
    ) as integer) as period_no,
    max(case when opens = 1 then ev_date end) over (
      partition by entity_type, entity_key order by seq rows between unbounded preceding and current row
    ) as period_start
  from sp3
),

res as (
  select
    entity_type, entity_key, seq, ev_date, kind_order, source_id, source_rank, raw_value,
    case when kind_order = 0 then raw_value end as eff_value,
    case when kind_order = 0 then 'accept' else 'end' end as action,
    cast(null as varchar) as rule,
    recorded_date, lds_first_seen, lineage_evidence,
    case when kind_order = 0 then period_no end as supports_no,
    case when opens = 1 then period_no end as opened_no,
    case when is_expired = 1 or changes = 1 or ends_open = 1 then period_no - opens end as closed_no,
    case
      when is_expired = 1 then exp_date
      when changes = 1 then cast({{ dbt.dateadd('day', -1, 'ev_date') }} as date)
      when ends_open = 1 then ev_date
    end as closed_end,
    case
      when is_expired = 1 then 'expiry'
      when changes = 1 then {{ sp_change_reason }}
      when ends_open = 1 then end_reason
    end as closed_reason,
    case when kind_order = 0 then raw_value end as cur_value,
    case when kind_order = 0 then period_start end as cur_start,
    case when kind_order = 0 then ev_date end as cur_last
  from sp4
)
{%- else %}
{%- if strategy == 'collapsed' %}
-- 4a. no max_regression and no expiry: a run of assertions with the same value (and the same
--     can_reopen) after an assertion behaves as its first, so only the first of each run enters the
--     state machine. A value that a remap rule can produce always starts a run.
runs0 as (
  select
    ev.*,
    case
      when kind_order = 0
        and lag(kind_order) over (partition by entity_type, entity_key order by seq) = 0
        and lag(raw_value) over (partition by entity_type, entity_key order by seq) = raw_value
        and lag(can_reopen) over (partition by entity_type, entity_key order by seq) = can_reopen
        {%- if remap_targets %}
        and raw_value not in ({{ dp__in(remap_targets) }})
        {%- endif %}
        then 0
      else 1
    end as is_head
  from ev
),

runs as (
  select
    runs0.*,
    cast(sum(is_head) over (
      partition by entity_type, entity_key order by seq rows between unbounded preceding and current row
    ) as integer) as run_no
  from runs0
),

-- run_last: the last evidence of the run. When its head is accepted the rest are too, so the state
-- after the run carries that date, as the recursive machine would
steps_in as (
  select * from (
    select
      runs.*,
      run_no as step_no,
      max(ev_date) over (partition by entity_type, entity_key, run_no) as run_last
    from runs
  ) as r
  where is_head = 1
),
{%- else %}
steps_in as (
  select ev.*, seq as step_no from ev
),
{%- endif %}

-- 4. the state machine
st as (
  select distinct
    entity_type,
    entity_key,
    cast(0 as integer) as step_no,
    cast(0 as integer) as seq,
    cast(null as date) as ev_date,
    cast(null as integer) as kind_order,
    cast(null as varchar) as source_id,
    cast(null as integer) as source_rank,
    cast(null as varchar) as raw_value,
    cast(null as date) as recorded_date,
    cast(null as timestamp) as lds_first_seen,
    cast(null as varchar) as lineage_evidence,
    cast(null as varchar) as cur_value,
    cast(null as date) as cur_start,
    cast(null as date) as cur_last,
    cast(0 as integer) as period_no,
    cast(0 as integer) as has_history,
    cast(null as varchar) as prev_value,
    cast(null as varchar) as action,
    cast(null as varchar) as rule,
    cast(null as varchar) as eff_value,
    cast(null as integer) as supports_no,
    cast(null as integer) as opened_no,
    cast(null as integer) as closed_no,
    cast(null as date) as closed_end,
    cast(null as varchar) as closed_reason
  from steps_in
  union all
  select
    s.entity_type,
    s.entity_key,
    e.step_no,
    e.seq,
    e.ev_date,
    e.kind_order,
    e.source_id,
    e.source_rank,
    e.raw_value,
    e.recorded_date,
    e.lds_first_seen,
    e.lineage_evidence,
    case when {{ opens }} then {{ eff }} when e.kind_order = 1 then null when {{ open }} then s.cur_value end,
    case when {{ opens }} then e.ev_date when e.kind_order = 1 then null when {{ open }} then s.cur_start end,
    case when {{ applied }} then {{ 'e.run_last' if strategy == 'collapsed' else 'e.ev_date' }} when e.kind_order = 1 then null when {{ open }} then s.cur_last end,
    s.period_no + case when {{ opens }} then 1 else 0 end,
    case when {{ applied }} then 1 else s.has_history end,
    case when {{ applied }} then {{ eff }} else s.prev_value end,
    case
      when not {{ is_assert }} then 'end'
      when {{ act }} = 'ignore' then 'ignore'
      when {{ blocked }} then 'not_reopened'
      else {{ act }}
    end,
    case when {{ is_assert }} then {{ rule }} end,
    case when {{ is_assert }} then {{ eff }} end,
    case when {{ applied }} then s.period_no + case when {{ opens }} then 1 else 0 end end,
    case when {{ opens }} then s.period_no + 1 end,
    case when {{ expired }} or {{ changes }} or {{ ends_open }} then s.period_no end,
    case
      when {{ expired }} then {{ exp_date }}
      when {{ changes }} then cast({{ dbt.dateadd('day', -1, 'e.ev_date') }} as date)
      when {{ ends_open }} then e.ev_date
    end,
    case
      when {{ expired }} then 'expiry'
      when {{ changes }} then {{ change_reason }}
      when {{ ends_open }} then e.end_reason
    end
  from st as s
  inner join steps_in as e
    on e.entity_type = s.entity_type and e.entity_key = s.entity_key and e.step_no = s.step_no + 1
),

{%- if strategy == 'collapsed' %}

-- 4b. the rest of each run repeats its first: accepted into the same period, or ignored the same way
res as (
  select
    entity_type, entity_key, seq, ev_date, kind_order, source_id, source_rank, raw_value, eff_value, action, rule,
    recorded_date, lds_first_seen, lineage_evidence,
    supports_no, opened_no, closed_no, closed_end, closed_reason, cur_value, cur_start,
    case when supports_no is not null then ev_date else cur_last end as cur_last
  from st
  where step_no > 0
  union all
  select
    r.entity_type, r.entity_key, r.seq, r.ev_date, r.kind_order, r.source_id, r.source_rank, r.raw_value,
    r.raw_value,
    case when h.action in ('ignore', 'not_reopened') then h.action else 'accept' end,
    case when h.action = 'ignore' then h.rule end,
    r.recorded_date, r.lds_first_seen, r.lineage_evidence,
    h.supports_no, cast(null as integer), cast(null as integer), cast(null as date), cast(null as varchar),
    h.cur_value, h.cur_start,
    case when h.supports_no is not null then r.ev_date else h.cur_last end
  from runs as r
  inner join st as h
    on h.entity_type = r.entity_type and h.entity_key = r.entity_key and h.step_no = r.run_no
  where r.is_head = 0
)
{%- else %}

res as (
  select
    entity_type, entity_key, seq, ev_date, kind_order, source_id, source_rank, raw_value, eff_value, action, rule,
    recorded_date, lds_first_seen, lineage_evidence,
    supports_no, opened_no, closed_no, closed_end, closed_reason, cur_value, cur_start, cur_last
  from st
  where step_no > 0
)
{%- endif %}
{%- endif %}

select
  entity_type, entity_key, seq, ev_date,
  case when kind_order = 0 then 'assertion' else 'end' end as event_kind,
  source_id, source_rank, raw_value, eff_value, action, rule,
  recorded_date, lds_first_seen, lineage_evidence,
  supports_no, opened_no, closed_no, closed_end, closed_reason,
  cur_value, cur_start, cur_last
from res

union all

-- same-day assertions that lost the tie: in the winner's lineage
select
  r.entity_type, r.entity_key, cast(null as integer), r.asserted_date, 'assertion',
  r.source_id, r.source_rank, r.raw_value, cast(null as varchar), 'outranked', cast(null as varchar),
  r.recorded_date, r.lds_first_seen, r.lineage_evidence,
  w.supports_no, cast(null as integer), cast(null as integer), cast(null as date), cast(null as varchar),
  cast(null as varchar), cast(null as date), cast(null as date)
from ranked as r
inner join res as w
  on w.entity_type = r.entity_type and w.entity_key = r.entity_key and w.ev_date = r.asserted_date and w.kind_order = 0
where r.day_rank > 1

union all

-- assertions removed by a platform rule (terminal values that passed them became end events)
select
  entity_type, entity_key, cast(null as integer), asserted_date, 'assertion',
  source_id, source_rank, raw_value, cast(null as varchar), 'ignore', platform_rule,
  recorded_date, lds_first_seen, lineage_evidence,
  cast(null as integer), cast(null as integer), cast(null as integer), cast(null as date), cast(null as varchar),
  cast(null as varchar), cast(null as date), cast(null as date)
from a1
where platform_rule is not null
{% endmacro %}


{#
  derivation: 'from_start' (an assertion-mode point: each period's derivation is that of the assertion
  that started it, R52) or a constant ('converged' for a pooled convergence).
  inputs, attributes, terminal_values: with 'from_start', the point's own model ([{id, model}]), its
  attributes ([[name, data_type, take]]) and its group's terminal values. A `start` attribute comes
  from the assertion that started the period; an `end` attribute from the assertion that ended it
  (the new value's, or the terminal value's), and is null when the engine ended it (expiry, death,
  ended_by) or the period is open (stage F3, R47). The steps are not changed: the assertions are
  joined back to the steps that applied them.
#}
{% macro dp_status_periods(definition_id, definition_version, derivation, status_group, steps_model, expiry, start_from, inputs=[], attributes=[], terminal_values=[]) %}
{%- set as_of = "cast('" ~ var('dp_as_of_date') ~ "' as date)" -%}
{%- set from_start = derivation == 'from_start' -%}
with steps as (
  select * from {{ ref(steps_model) }}
),

opened as (
  select entity_type, entity_key, opened_no as period_no, eff_value as status_value, ev_date as start_date,
    seq as open_seq
  from steps
  where opened_no is not null
),
{%- if from_start %}

-- the assertions, to join back to the steps that applied them (attributes prefixed: they may share
-- a name with a step column)
assertions as (
  {%- for i in inputs %}
  select
    cast('{{ i.id }}' as varchar) as source_id,
    cast({{ loop.index }} as integer) as source_rank,
    entity_type,
    entity_key,
    status_value,
    presumed_start as asserted_date,
    recorded_date,
    lds_first_seen,
    lineage_evidence,
    derivation
    {%- for a in attributes %},
    {{ a[0] }} as dp__a_{{ a[0] }}
    {%- endfor %}
  from {{ ref(i.model) }}
  {{ 'union all' if not loop.last }}
  {%- endfor %}
),

-- each assertion step's assertion: the day's winner (same source, date, value and lineage)
step_assertion as (
  select *
  from (
    select
      st.entity_type, st.entity_key, st.seq, a.derivation
      {%- for a in attributes %}, a.dp__a_{{ a[0] }}{% endfor %},
      row_number() over (
        partition by st.entity_type, st.entity_key, st.seq
        order by coalesce(a.recorded_date, cast('1900-01-01' as date)) desc, a.derivation
          {%- for a in attributes %}, cast(a.dp__a_{{ a[0] }} as varchar){% endfor %}
      ) as rn
    from steps as st
    inner join assertions as a
      on a.source_id = st.source_id and a.entity_type = st.entity_type and a.entity_key = st.entity_key
        and a.asserted_date = st.ev_date and a.status_value = st.raw_value
        and a.lineage_evidence = st.lineage_evidence
    where st.seq is not null and st.source_id is not null  -- applied assertions only (not outranked or ignored)
  ) as x
  where rn = 1
),

-- the assertion that ended each period, where one did
end_assertion as (
  select st.entity_type, st.entity_key, st.closed_no as period_no
    {%- for a in attributes %}, sa.dp__a_{{ a[0] }}{% endfor %}
  from steps as st
  inner join step_assertion as sa
    on sa.entity_type = st.entity_type and sa.entity_key = st.entity_key and sa.seq = st.seq
  where st.closed_no is not null
    and st.closed_reason in ('progression', 'regression', 'contested_or_countermanded')
  {%- if terminal_values %}
  union all
  -- a terminal value ends the period on its date: the best-ranked terminal assertion of that date
  select entity_type, entity_key, period_no
    {%- for a in attributes %}, dp__a_{{ a[0] }}{% endfor %}
  from (
    select
      st.entity_type, st.entity_key, st.closed_no as period_no
      {%- for a in attributes %}, a.dp__a_{{ a[0] }}{% endfor %},
      row_number() over (
        partition by st.entity_type, st.entity_key, st.closed_no
        order by a.source_rank, coalesce(a.recorded_date, cast('1900-01-01' as date)) desc, a.lineage_evidence
      ) as rn
    from steps as st
    inner join assertions as a
      on a.entity_type = st.entity_type and a.entity_key = st.entity_key and a.asserted_date = st.closed_end
        and a.status_value in ({{ dp__in(terminal_values) }})
    where st.closed_no is not null and st.closed_reason = 'terminating_clinical_event'
      -- not one the steps ignored (a platform rule: after death, dated after load, ...)
      and not exists (
        select 1 from steps as i
        where i.action = 'ignore' and i.seq is null
          and i.source_id = a.source_id and i.entity_type = a.entity_type and i.entity_key = a.entity_key
          and i.ev_date = a.asserted_date and i.raw_value = a.status_value
          and i.lineage_evidence = a.lineage_evidence
      )
  ) as y
  where rn = 1
  {%- endif %}
),
{%- endif %}

last_state as (
  select *
  from (
    select steps.*, row_number() over (partition by entity_type, entity_key order by seq desc) as rn
    from steps
    where seq is not null
  ) as x
  where rn = 1
),

closed as (
  select entity_type, entity_key, closed_no as period_no, closed_end, closed_reason
  from steps
  where closed_no is not null
  {%- if expiry %}
  union all
  -- still open at the last event, expired by the as-of date
  select entity_type, entity_key, period_no, exp_date, 'expiry'
  from (
    select
      entity_type, entity_key, cur_start, cur_last,
      (select max(o.period_no) from opened as o
        where o.entity_type = last_state.entity_type and o.entity_key = last_state.entity_key) as period_no,
      cast({{ dbt.dateadd('day', expiry['days'], 'cur_start' if expiry['from'] == 'start' else 'cur_last') }} as date)
        as exp_date
    from last_state
    where cur_value is not null
  ) as y
  where exp_date < {{ as_of }}
  {%- endif %}
),

support as (
  select
    entity_type, entity_key, supports_no as period_no, ev_date, source_rank, recorded_date, lds_first_seen,
    lineage_evidence, action,
    row_number() over (
      partition by entity_type, entity_key, supports_no
      order by source_rank, coalesce(recorded_date, cast('1900-01-01' as date)) desc, ev_date
    ) as rank_in_period
  from steps
  where supports_no is not null
),

periods as (
  select
    o.entity_type, o.entity_key, o.period_no, o.status_value,
    {%- if start_from == 'highest_rank' %}
    (select min(s.ev_date) from support as s
      where s.entity_type = o.entity_type and s.entity_key = o.entity_key and s.period_no = o.period_no
        and s.rank_in_period = 1) as start_date,
    {%- else %}
    o.start_date,
    {%- endif %}
    c.closed_end as end_date,
    c.closed_reason as end_reason,
    o.open_seq
  from opened as o
  left join closed as c
    on c.entity_type = o.entity_type and c.entity_key = o.entity_key and c.period_no = o.period_no
),

evidence as (
  select
    entity_type, entity_key, period_no,
    '[' || {{ dbt.listagg('substring(lineage_evidence, 2, length(lineage_evidence) - 2)', "','", 'order by ev_date, source_rank, lineage_evidence') }} || ']'
      as lineage_evidence,
    min(lds_first_seen) as lds_first_seen,
    min(ev_date) as clinically_first_dated,
    min(recorded_date) as recorded_date,
    max(case when action = 'remap' then 1 else 0 end) as has_remap
  from support
  group by entity_type, entity_key, period_no
),

ignored as (
  select entity_type, entity_key, ev_date from steps where action = 'ignore'
)

select
  {%- if start_from == 'highest_rank' %}
  {{ dp_key("'" ~ definition_id ~ "'", 'p.entity_key') }} as data_point_key,
  {%- else %}
  {{ dp_key("'" ~ definition_id ~ "'", 'p.entity_key', 'cast(p.start_date as varchar)') }} as data_point_key,
  {%- endif %}
  cast('{{ definition_id }}' as varchar) as data_point_id,
  cast({{ definition_version }} as integer) as definition_version,
  p.entity_type,
  p.entity_key,
  {%- if from_start %}
  cast(sa.derivation as varchar) as derivation,
  {%- else %}
  cast('{{ derivation }}' as varchar) as derivation,
  {%- endif %}
  cast(null as double) as confidence,
  v.lineage_evidence,
  v.lds_first_seen,
  cast('{{ status_group }}' as varchar) as status_group,
  p.status_value,
  v.clinically_first_dated,
  v.recorded_date,
  p.start_date as presumed_start,
  p.end_date as presumed_end,
  p.end_reason,
  (
    v.has_remap = 1
    or exists (
      select 1 from ignored as i
      where i.entity_type = p.entity_type and i.entity_key = p.entity_key
        and i.ev_date >= p.start_date and i.ev_date <= coalesce(p.end_date, {{ dp_far() }})
    )
  ) as has_quality_flags
  {%- for a in attributes %},
  cast({{ 'sa' if a[2] == 'start' else 'ea' }}.dp__a_{{ a[0] }} as {{ a[1] }}) as {{ a[0] }}
  {%- endfor %}
from periods as p
inner join evidence as v
  on v.entity_type = p.entity_type and v.entity_key = p.entity_key and v.period_no = p.period_no
{%- if from_start %}
left join step_assertion as sa
  on sa.entity_type = p.entity_type and sa.entity_key = p.entity_key and sa.seq = p.open_seq
left join end_assertion as ea
  on ea.entity_type = p.entity_type and ea.entity_key = p.entity_key and ea.period_no = p.period_no
{%- endif %}
{% endmacro %}
