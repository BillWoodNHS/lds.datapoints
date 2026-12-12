{#
  The optional incremental hook for accounting (docs/design/accounting-at-scale.md).

  An accounting definition with accounting.incremental: true reads only the source rows loaded since
  the last build:

      where loaded_at >= {{ dp_since() }}

  so its own model holds only those events. dpengine generates two incremental models from it:

    <model>__events          every event, one row per data_point_key (generated SQL)
    <model>__periods_build   the periods and rebuild markers (dp_accounting_periods_incremental, below)
    <model>__periods         a view of the periods, without the markers

  dp_since() is the latest lds_first_seen already in <model>__events: the last load read. The bound is
  inclusive: rows loaded at that instant are read again (the store's key keeps one of each), so a
  load committed in two parts at one instant is not missed. It is the start of time on the first build
  (no store yet) and on a full refresh, so the definition reads everything. It reads the store without ref(), so the store is not an input of the definition (that
  would be a cycle): the definition runs first and sees the store as the last build left it.

  Reading the store here is the one table read a definition makes outside ref(): it is the
  definition's own event store, written by the engine (rule 4; docs/principles.md). A source row is
  assumed to keep its loaded_at, and rows are assumed never to be loaded with an earlier loaded_at
  than rows already read (OQ67). A row deleted from the source needs a full refresh to leave the
  store: run one on a schedule (docs/known-gaps.md). One row per source record: an incremental
  definition may not group (dpengine validate), since a roll-up read incrementally would replace the
  stored row with only the new records.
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
  The periods of an incremental accounting phenotype, into <model>__periods_build (delete and insert
  per patient; <model>__periods is a view of it without the markers). In full on the first build and
  on a full refresh. Otherwise only for the patients whose periods can have changed, each rebuilt from
  all its events in the store:
    1. patients with rows in the definition's model: new, late or re-read in this build;
    2. patients with rows in the store as new as, or newer than, the store's newest row when the
       periods were last built (dp_store_seen; inclusive, like dp_since()): rows stored by a build
       whose periods failed or were not selected;
    3. patients with an event arriving or leaving its window between the as-of instant their periods
       were last built for (dp_as_of_end, per patient) and this build's, in either direction; and
       patients in the store with no row here yet;
    4. patients with periods here and no events left in the store (a full refresh of the definition
       and its store after rows were deleted from the source): they keep only a marker.
  Every rebuilt patient also gets one marker row (is_rebuild_marker), so delete+insert clears its old
  periods even when it now has none (the as-of date moved back before all its events). A patient
  touched by none of these has exactly the periods it had. dp_as_of_end, dp_store_seen and
  is_rebuild_marker are the build table's own: the view selects the contract's columns.
#}
{% macro dp_accounting_periods_incremental(definition_id, definition_version, events_model, store_model, measure, window_length, window_unit, tally, tally_unit) %}
{%- set as_of_end = "cast(" ~ dbt.dateadd('day', 1, "cast('" ~ var('dp_as_of_date') ~ "' as date)") ~ " as timestamp)" -%}
{%- set store_seen = "(select max(lds_first_seen) from " ~ ref(store_model) ~ ")" -%}
{%- if is_incremental() -%}
  {%- set leave_at = "cast(" ~ dbt.dateadd(window_unit, window_length, 'cast(s.event_at as timestamp)') ~ " as timestamp)" -%}
  {%- set touched -%}
    select entity_type, entity_key from {{ ref(events_model) }}
    union
    select entity_type, entity_key from {{ ref(store_model) }}
    where lds_first_seen >= (select max(dp_store_seen) from {{ this }})
    union
    select s.entity_type, s.entity_key
    from {{ ref(store_model) }} as s
    left join (
      select entity_type, entity_key, max(dp_as_of_end) as prev_end
      from {{ this }}
      group by entity_type, entity_key
    ) as b
      on b.entity_type = s.entity_type and b.entity_key = s.entity_key
    where b.prev_end is null
      or (cast(s.event_at as timestamp) >= least(b.prev_end, {{ as_of_end }})
        and cast(s.event_at as timestamp) < greatest(b.prev_end, {{ as_of_end }}))
      or ({{ leave_at }} >= least(b.prev_end, {{ as_of_end }})
        and {{ leave_at }} < greatest(b.prev_end, {{ as_of_end }}))
    union
    select b.entity_type, b.entity_key
    from {{ this }} as b
    left join (select distinct entity_type, entity_key from {{ ref(store_model) }}) as s
      on s.entity_type = b.entity_type and s.entity_key = b.entity_key
    where not b.is_rebuild_marker and s.entity_key is null
  {%- endset -%}
{%- else -%}
  {%- set touched -%}select distinct entity_type, entity_key from {{ ref(store_model) }}{%- endset -%}
{%- endif -%}
{%- set events -%}
  select s.*
  from {{ ref(store_model) }} as s
  inner join (select distinct entity_type, entity_key from ({{ touched }}) as t0) as t
    on t.entity_type = s.entity_type and t.entity_key = s.entity_key
{%- endset %}
with touched as (
  select distinct entity_type, entity_key from ({{ touched }}) as t0
)

select
  p.*,
  false as is_rebuild_marker,
  {{ as_of_end }} as dp_as_of_end,
  {{ store_seen }} as dp_store_seen
from (
  {{ dp_accounting_periods(definition_id=definition_id, definition_version=definition_version,
       events_model=none, measure=measure, window_length=window_length, window_unit=window_unit,
       tally=tally, tally_unit=tally_unit, events_sql=events) }}
) as p

union all

-- one marker per rebuilt patient: clears its old rows, kept out of <model>__periods
select
  cast(null as varchar) as data_point_key,
  cast('{{ definition_id }}' as varchar) as data_point_id,
  cast({{ definition_version }} as integer) as definition_version,
  entity_type,
  entity_key,
  cast(null as varchar) as derivation,
  cast(null as double) as confidence,
  cast(null as varchar) as lineage_evidence,
  cast(null as timestamp) as lds_first_seen,
  cast('{{ measure }}' as varchar) as measure,
  cast({{ window_length }} as integer) as window_length,
  cast('{{ window_unit }}' as varchar) as window_unit,
  cast(null as timestamp) as valid_from,
  cast(null as timestamp) as valid_to,
  cast(null as double) as tally_value,
  cast('{{ tally_unit }}' as varchar) as tally_unit,
  true as is_rebuild_marker,
  {{ as_of_end }} as dp_as_of_end,
  {{ store_seen }} as dp_store_seen
from touched
{% endmacro %}
