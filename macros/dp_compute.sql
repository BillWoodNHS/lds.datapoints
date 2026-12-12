{#
  Warehouse size classes (docs/design/accounting-at-scale.md). A definition declares meta.dp.compute
  (xs, s, m, l, xl, 2xl); the models dpengine generates from it carry meta.dp_compute. The platform's
  pre-hook (dbt_project.yml, definitions and generated folders) switches the session to the class's
  warehouse before the model is built, and the post-hook switches back to the target's warehouse.

  Each class's warehouse comes from the environment: DP_WAREHOUSE_XS ... DP_WAREHOUSE_2XL, set by the
  pipeline per environment (OQ17). With the variable unset there is no switch: the model runs on the
  target's warehouse. A definition never names a warehouse (guards.py refuses snowflake_warehouse in
  its properties).

  Never on the pr target, which builds untrusted SQL: a pull request may not choose its warehouse
  (rule 10; OQ66). Only on Snowflake: on DuckDB the hooks render nothing, and dbt skips an empty hook.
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

{# The warehouse of a class in this environment, or none: no switch. #}
{% macro dp_compute_warehouse(cls) %}
  {{ return(env_var('DP_WAREHOUSE_' ~ (cls | upper), '') or none) }}
{% endmacro %}

{# The warehouse to switch to for this model, or none. #}
{% macro dp_compute_switch(node) %}
  {%- if target.type != 'snowflake' or target.name == 'pr' -%}{{ return(none) }}{%- endif -%}
  {%- set cls = dp_compute_class(node) -%}
  {{ return(dp_compute_warehouse(cls) if cls else none) }}
{% endmacro %}

{% macro dp_use_compute() %}
  {%- if execute -%}
    {%- set wh = dp_compute_switch(model) -%}
    {%- if wh -%}use warehouse {{ wh }}{%- endif -%}
  {%- endif -%}
{% endmacro %}

{% macro dp_restore_compute() %}
  {%- if execute and dp_compute_switch(model) -%}use warehouse {{ target.warehouse }}{%- endif -%}
{% endmacro %}
