{#
  The optional incremental hook for accounting (docs/design/accounting-at-scale.md).

  An accounting definition with accounting.incremental: true reads only the source rows loaded since
  the last build:

      where loaded_at > {{ dp_since() }}

  so its own model holds only those events. dpengine generates two incremental models from it:

    <model>__events   every event, one row per data_point_key (dp_accounting_events, generated SQL)
    <model>__periods  the periods (dp_accounting_periods_incremental, below)

  dp_since() is the latest lds_first_seen already in <model>__events: the last load read. It is the
  start of time on the first build (no store yet) and on a full refresh, so the definition reads
  everything. It reads the store without ref(), so the store is not an input of the definition (that
  would be a cycle): the definition runs first and sees the store as the last build left it.

  A source row is assumed to keep its loaded_at; rows loaded at the same instant as the last load read
  are assumed to have been read with it. A row deleted or changed in place in the source needs a full
  refresh to leave the store: run one on a schedule (docs/known-gaps.md).
#}

{% macro dp_since() %}
  {%- set epoch = "cast('1900-01-01' as timestamp)" -%}
  {%- if not execute or flags.FULL_REFRESH -%}
    {{ return(epoch) }}
  {%- endif -%}
  {%- set store_name = model.name ~ '__events' -%}
  {%- set found = [] -%}
  {%- for n in graph.nodes.values() if n.resource_type == 'model' and n.name == store_name -%}
    {%- do found.append(n) -%}
  {%- endfor -%}
  {%- if found | length == 0 -%}
    {{ exceptions.raise_compiler_error('dp_since(): ' ~ model.name ~ ' has no event store ' ~ store_name ~ ': declare accounting.incremental: true and run dpengine generate') }}
  {%- endif -%}
  {%- set store = adapter.get_relation(database=found[0].database, schema=found[0].schema, identifier=found[0].alias) -%}
  {%- if store is none -%}
    {{ return(epoch) }}
  {%- endif -%}
  {{ return("(select coalesce(max(lds_first_seen), " ~ epoch ~ ") from " ~ store ~ ")") }}
{% endmacro %}

{#
  The periods of an incremental accounting phenotype. In full on the first build and on a full
  refresh. Otherwise only for the patients whose periods can have changed, each rebuilt from all its
  events in the store (delete+insert on the patient, generated config):
    1. patients with events in the definition's model: new, late or reloaded;
    2. patients with an event arriving or leaving its window between the as-of instant of the last
       build (dp_as_of_end, kept on every row) and this one's, in either direction.
  A patient touched by neither has exactly the periods it had. dp_as_of_end is not in the contract:
  the canonical tables select the contract's columns.
#}
{% macro dp_accounting_periods_incremental(definition_id, definition_version, events_model, store_model, measure, window_length, window_unit, tally, tally_unit) %}
{%- set as_of_end = "cast(" ~ dbt.dateadd('day', 1, "cast('" ~ var('dp_as_of_date') ~ "' as date)") ~ " as timestamp)" -%}
{%- if is_incremental() -%}
  {%- set leave_at = "cast(" ~ dbt.dateadd(window_unit, window_length, 'cast(s.event_at as timestamp)') ~ " as timestamp)" -%}
  {%- set events -%}
  select s.*
  from {{ ref(store_model) }} as s
  inner join (
    select entity_type, entity_key from {{ ref(events_model) }}
    union
    select s.entity_type, s.entity_key
    from {{ ref(store_model) }} as s
    cross join (select max(dp_as_of_end) as prev_end from {{ this }}) as b
    where b.prev_end is not null
      and (
        (cast(s.event_at as timestamp) >= least(b.prev_end, {{ as_of_end }})
          and cast(s.event_at as timestamp) < greatest(b.prev_end, {{ as_of_end }}))
        or ({{ leave_at }} >= least(b.prev_end, {{ as_of_end }})
          and {{ leave_at }} < greatest(b.prev_end, {{ as_of_end }}))
      )
  ) as touched
    on touched.entity_type = s.entity_type and touched.entity_key = s.entity_key
  {%- endset -%}
{%- else -%}
  {%- set events -%}select * from {{ ref(store_model) }}{%- endset -%}
{%- endif %}
select
  p.*,
  {{ as_of_end }} as dp_as_of_end
from (
  {{ dp_accounting_periods(definition_id=definition_id, definition_version=definition_version,
       events_model=none, measure=measure, window_length=window_length, window_unit=window_unit,
       tally=tally, tally_unit=tally_unit, events_sql=events) }}
) as p
{% endmacro %}
