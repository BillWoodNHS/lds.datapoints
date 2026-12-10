{#
  Declared attributes (stage F1, docs/design/phenotype-views.md, R46).

  A phenotype emits its declared attributes as typed columns after its contract columns. The
  generated canonical tables pack them into one `attributes` column: VARIANT on Snowflake, JSON on
  DuckDB, null for a phenotype that declares none. dp_attr() reads one back with its declared type,
  the same way on both platforms (rule 9).
#}

{% macro dp_attributes_type() %}
  {{ return(adapter.dispatch('dp_attributes_type', 'lds_datapoints')()) }}
{% endmacro %}

{% macro default__dp_attributes_type() %}json{% endmacro %}

{% macro snowflake__dp_attributes_type() %}variant{% endmacro %}


{# names: the attribute columns of the row, packed under their own names. #}
{% macro dp_pack_attributes(names) %}
  {{ return(adapter.dispatch('dp_pack_attributes', 'lds_datapoints')(names)) }}
{% endmacro %}

{% macro default__dp_pack_attributes(names) -%}
  json_object({% for n in names %}'{{ n }}', {{ n }}{% if not loop.last %}, {% endif %}{% endfor %})
{%- endmacro %}

{# object_construct leaves out null values: dp_attr() reads a missing key as null. #}
{% macro snowflake__dp_pack_attributes(names) -%}
  object_construct({% for n in names %}'{{ n }}', {{ n }}{% if not loop.last %}, {% endif %}{% endfor %})
{%- endmacro %}


{# expr: the attributes column; name: an attribute; data_type: its declared type. #}
{% macro dp_attr(expr, name, data_type) %}
  {{ return(adapter.dispatch('dp_attr', 'lds_datapoints')(expr, name, data_type)) }}
{% endmacro %}

{% macro default__dp_attr(expr, name, data_type) -%}
  cast(json_extract_string({{ expr }}, '$.{{ name }}') as {{ data_type }})
{%- endmacro %}

{% macro snowflake__dp_attr(expr, name, data_type) -%}
  cast(get({{ expr }}, '{{ name }}') as {{ data_type }})
{%- endmacro %}
