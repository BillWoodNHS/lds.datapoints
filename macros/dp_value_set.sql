{#
  dp_value_set('<value set id>'): the codes of a value set, at the version the calling definition
  pins in meta.dp.terminology. Use it as a relation:

    inner join {{ dp_value_set('qof.diabetes_dx') }} as vs on vs.code = cast(o.snomed_code as varchar)

  It reads the generated dp_value_sets model, which unions the interim seeds under seeds/value_sets/ and
  will later select from the ontology project's source (docs/design/structure-and-value-sets.md).
  dpengine validate checks that every call is pinned, and every pin is used.
#}
{% macro dp_value_set(value_set_id) %}
  {%- set pin = namespace(version=none) -%}
  {%- if execute -%}
    {%- set dp = (model.config.get('meta') or {}).get('dp') or {} -%}
    {%- for t in dp.get('terminology') or [] -%}
      {%- if t.get('value_set') == value_set_id -%}{%- set pin.version = t.get('version') -%}{%- endif -%}
    {%- endfor -%}
    {%- if pin.version is none -%}
      {{ exceptions.raise_compiler_error(
        "dp_value_set('" ~ value_set_id ~ "'): pin a version in meta.dp.terminology of " ~ model.name) }}
    {%- endif -%}
  {%- endif -%}
  (
    select code
    from {{ ref('dp_value_sets') }}
    where value_set_id = '{{ value_set_id }}' and value_set_version = '{{ pin.version }}'
  )
{%- endmacro %}
