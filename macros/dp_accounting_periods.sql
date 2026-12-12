{#
  Accounting as periods (stage F4, R53 to R56; docs/design/accounting-periods.md).

  An accounting definition emits events: one row per thing to count, with `event_at` (a timestamp)
  and, for tally: sum, `event_amount`. dp_accounting_periods() writes the periods over which the
  answer (how many events, or their sum, in the rolling window) is exactly the same:

    1. an event at e counts at every instant from e up to, not including, e plus the window
       (dbt.dateadd: minutes to years; defined forwards from the event, so month ends agree);
    2. the answer can change only when an event arrives or leaves the window: those instants are the
       change points, up to the end of dp_as_of_date;
    3. the answer at each change point is the count (or sum) of the events counting then; neighbouring
       change points with the same answer merge into one period;
    4. periods with a zero answer are not stored (R54: no row means zero). The last period still
       holding at the end of the as-of date is open (valid_to null).

  valid_from is included and valid_to is not (R56). A period's lineage is every event counted at any
  time in it; its derivation is that of those events when they all share one, otherwise induced
  (OQ64). No work is done per day or per minute: a patient has at most about two rows per event.

  Called from SQL that dpengine GENERATES (models/generated/accounting/). Do not call it by hand.
  `events_sql` (a select of the events contract) replaces `events_model`: for the incremental build
  (dp_accounting_periods_incremental) and tests.
#}

{% macro dp_accounting_periods(definition_id, definition_version, events_model, measure, window_length, window_unit, tally, tally_unit, events_sql=none) %}
{%- if window_unit not in ('minute', 'hour', 'day', 'week', 'month', 'year') -%}
  {{ exceptions.raise_compiler_error('dp_accounting_periods: unknown window unit ' ~ window_unit) }}
{%- endif -%}
{%- if tally not in ('count', 'sum') -%}
  {{ exceptions.raise_compiler_error('dp_accounting_periods: unknown tally ' ~ tally) }}
{%- endif -%}
{%- set as_of_end = "cast(" ~ dbt.dateadd('day', 1, "cast('" ~ var('dp_as_of_date') ~ "' as date)") ~ " as timestamp)" -%}
with ev as (
  select
    entity_type,
    entity_key,
    cast(event_at as timestamp) as event_at,
    cast({{ dbt.dateadd(window_unit, window_length, 'cast(event_at as timestamp)') }} as timestamp) as leave_at,
    {%- if tally == 'sum' %}
    cast(event_amount as double) as amount,
    {%- else %}
    cast(1 as double) as amount,
    {%- endif %}
    derivation,
    lineage_evidence,
    lds_first_seen
  from {% if events_sql is not none %}({{ events_sql }}) as events_in{% else %}{{ ref(events_model) }}{% endif %}
  where event_at is not null
    and cast(event_at as timestamp) < {{ as_of_end }}
    {%- if tally == 'sum' %}
    and event_amount is not null
    {%- endif %}
),

-- 2. the instants the answer can change: an event arrives, or leaves the window
points as (
  select entity_type, entity_key, event_at as t from ev
  union
  select entity_type, entity_key, leave_at from ev where leave_at < {{ as_of_end }}
),

-- 3. the answer at each change point
answers as (
  select
    p.entity_type,
    p.entity_key,
    p.t,
    coalesce(sum(e.amount), 0) as tally_value
  from points as p
  left join ev as e
    on e.entity_type = p.entity_type and e.entity_key = p.entity_key
      and e.event_at <= p.t and e.leave_at > p.t
  group by p.entity_type, p.entity_key, p.t
),

changes as (
  select
    answers.*,
    lag(tally_value) over (partition by entity_type, entity_key order by t) as prev_value
  from answers
),

-- neighbouring change points with the same answer are one period
periods as (
  select
    entity_type,
    entity_key,
    t as valid_from,
    lead(t) over (partition by entity_type, entity_key order by t) as valid_to,
    tally_value
  from changes
  where prev_value is null or prev_value <> tally_value
),

-- 4. no row means zero
kept as (
  select * from periods where tally_value <> 0
),

-- every event counted at any time in the period
evidence as (
  select
    k.entity_type,
    k.entity_key,
    k.valid_from,
    '[' || {{ dbt.listagg('substring(e.lineage_evidence, 2, length(e.lineage_evidence) - 2)', "','", 'order by e.event_at, e.lineage_evidence') }} || ']'
      as lineage_evidence,
    min(e.lds_first_seen) as lds_first_seen,
    min(e.derivation) as min_derivation,
    max(e.derivation) as max_derivation
  from kept as k
  inner join ev as e
    on e.entity_type = k.entity_type and e.entity_key = k.entity_key
      and e.event_at < coalesce(k.valid_to, {{ as_of_end }}) and e.leave_at > k.valid_from
  group by k.entity_type, k.entity_key, k.valid_from
)

select
  {{ dp_key("'" ~ definition_id ~ "'", 'k.entity_key', dbt.datediff("cast('1970-01-01' as timestamp)", 'k.valid_from', 'second')) }} as data_point_key,
  cast('{{ definition_id }}' as varchar) as data_point_id,
  cast({{ definition_version }} as integer) as definition_version,
  k.entity_type,
  k.entity_key,
  cast(case when v.min_derivation = v.max_derivation then v.min_derivation else 'induced' end as varchar)
    as derivation,
  cast(null as double) as confidence,
  v.lineage_evidence,
  v.lds_first_seen,
  cast('{{ measure }}' as varchar) as measure,
  cast({{ window_length }} as integer) as window_length,
  cast('{{ window_unit }}' as varchar) as window_unit,
  cast(k.valid_from as timestamp) as valid_from,
  cast(k.valid_to as timestamp) as valid_to,
  cast(k.tally_value as double) as tally_value,
  cast('{{ tally_unit }}' as varchar) as tally_unit
from kept as k
inner join evidence as v
  on v.entity_type = k.entity_type and v.entity_key = k.entity_key and v.valid_from = k.valid_from
{% endmacro %}
