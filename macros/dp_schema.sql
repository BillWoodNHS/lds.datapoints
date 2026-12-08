{#
  Schema routing.
    dev / pr targets : everything lands in the developer's / PR's own schema, prefixed.
    uat / prod       : the custom schema as written (canonical/presented already carry *_uat names);
                       phenotype models in lifecycle 'uat' are routed to <schema>_uat so a candidate
                       version never shares a schema with production output.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
  {%- set dp = (node.config.meta or {}).get('dp', {}) -%}
  {%- if custom_schema_name is none -%}
    {{ target.schema }}
  {%- elif target.name in ['dev', 'pr'] -%}
    {{ target.schema }}_{{ custom_schema_name | trim }}
  {%- elif dp.get('lifecycle') == 'uat' -%}
    {{ custom_schema_name | trim }}_uat
  {%- else -%}
    {{ custom_schema_name | trim }}
  {%- endif -%}
{%- endmacro %}
