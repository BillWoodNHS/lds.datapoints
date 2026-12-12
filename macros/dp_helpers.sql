{# Helpers for definition authors. #}

{#
  Stable surrogate key. Pass SQL expressions as strings.
  Example: {{ dp_key("'qof.diabetes.gp'", "entity_key", "min(clinical_date)") }}
#}
{% macro dp_key() %}
  md5(concat_ws('|'
    {%- for part in varargs %}, cast({{ part }} as varchar){% endfor -%}
  ))
{% endmacro %}

{#
  Lineage for an aggregated definition: ONE evidence set containing the source records that
  were aggregated into the row. Use inside a GROUP BY query.
    ref     : the source table, e.g. 'olids.observation'
    key_expr: SQL expression for the source record's primary key
  Produces: [[{"ref": "olids.observation", "keys": ["id1", "id2"]}]]
#}
{% macro dp_lineage_json(ref, key_expr) %}
  ('[[{"ref":"{{ ref }}","keys":["' || {{ dbt.listagg("cast(" ~ key_expr ~ " as varchar)", "'\",\"'") }} || '"]}]]')
{% endmacro %}

{# The far-future sentinel used internally to treat open intervals as ending at +infinity. #}
{% macro dp_far() %}cast('9999-12-31' as date){% endmacro %}

{# Before any date a record could hold: an undated start is open. #}
{% macro dp_near() %}cast('0001-01-01' as date){% endmacro %}

{#
  Merge overlapping or adjacent intervals per partition.
    source_sql   : a SELECT returning the partition columns, a start and a (nullable) end
    partition_by : comma-separated partition columns
  Returns a SELECT of partition columns, merged start and end (null = open).
#}
{% macro dp_merge_intervals(source_sql, partition_by, start_col='start_date', end_col='end_date') %}
  with _src as (
    select *, coalesce({{ end_col }}, {{ dp_far() }}) as _e from ({{ source_sql }}) as _x
  ),
  _w as (
    select *, max(_e) over (
      partition by {{ partition_by }} order by {{ start_col }}, _e
      rows between unbounded preceding and 1 preceding) as _prev
    from _src
  ),
  _f as (
    select *, case
      when _prev is null then 1
      when _prev = {{ dp_far() }} then 0
      when {{ start_col }} > cast({{ dbt.dateadd('day', 1, '_prev') }} as date) then 1
      else 0 end as _new
    from _w
  ),
  _g as (
    select *, sum(_new) over (
      partition by {{ partition_by }} order by {{ start_col }}, _e
      rows between unbounded preceding and current row) as _grp
    from _f
  )
  select
    {{ partition_by }},
    min({{ start_col }}) as {{ start_col }},
    case when max(_e) = {{ dp_far() }} then null else max(_e) end as {{ end_col }}
  from _g
  group by {{ partition_by }}, _grp
{% endmacro %}

{#
  A ratio as recorded (stage F5, R60): "6/9" (Snellen acuity), "1/64" (a titre). Whole numbers
  without a decimal point, others rounded to six places, the same on DuckDB and Snowflake; null
  unless both parts are present. A whole number beyond 1e15 (or inf) is not cast to bigint, which
  would fail the build.
#}
{% macro dp_ratio_text(numerator, denominator) -%}
  case when {{ numerator }} is null or {{ denominator }} is null then null
       else {{ dp__number_text(numerator) }} || '/' || {{ dp__number_text(denominator) }} end
{%- endmacro %}

{% macro dp__number_text(x) -%}
  case when abs({{ x }}) < 1e15 and {{ x }} = floor({{ x }}) then cast(cast({{ x }} as bigint) as varchar)
       else cast(round({{ x }}, 6) as varchar) end
{%- endmacro %}
