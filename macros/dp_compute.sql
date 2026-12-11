{#
  Warehouse size classes (docs/design/accounting-at-scale.md). A definition declares meta.dp.compute
  (xs, s, m, l, xl, 2xl); the models dpengine generates from it carry meta.dp_compute. The platform's
  pre-hook (dbt_project.yml, definitions and generated folders) switches the session to the class's
  warehouse before the model is built, and the post-hook switches back to the target's warehouse.

  Each class's warehouse comes from the environment: DP_WAREHOUSE_XS ... DP_WAREHOUSE_2XL, set by the
  pipeline per environment (OQ17). The defaults are placeholder names (docs/placeholders.md). A
  definition never names a warehouse (guards.py refuses snowflake_warehouse in its properties).

  Only on Snowflake: on DuckDB the hooks render nothing, and dbt skips an empty hook.
#}

{% macro dp_compute_classes() %}{{ return(['xs', 's', 'm', 'l', 'xl', '2xl']) }}{% endmacro %}

{# The class of a model: a definition's meta.dp.compute, or a generated model's meta.dp_compute. #}
{% macro dp_compute_class(node) %}
  {%- set meta = node.config.meta or {} -%}
  {%- set cls = (meta.get('dp') or {}).get('compute') or meta.get('dp_compute') -%}
  {%- if cls and cls not in dp_compute_classes() -%}
    {{ exceptions.raise_compiler_error('unknown warehouse size class ' ~ cls ~ ' on ' ~ node.name) }}
  {%- endif -%}
  {{ return(cls or none) }}
{% endmacro %}

{% macro dp_compute_warehouse(cls) %}
  {{ return(env_var('DP_WAREHOUSE_' ~ (cls | upper), 'LDS_DP_WH_' ~ (cls | upper))) }}
{% endmacro %}

{% macro dp_use_compute() %}
  {%- if execute and target.type == 'snowflake' -%}
    {%- set cls = dp_compute_class(model) -%}
    {%- if cls -%}use warehouse {{ dp_compute_warehouse(cls) }}{%- endif -%}
  {%- endif -%}
{% endmacro %}

{% macro dp_restore_compute() %}
  {%- if execute and target.type == 'snowflake' and dp_compute_class(model) -%}
    use warehouse {{ target.warehouse }}
  {%- endif -%}
{% endmacro %}
