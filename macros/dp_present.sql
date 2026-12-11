{#
  Presentation layer: what a subscriber sees.

  Reads the canonical table of a type and, for the calling subscriber:
    1. finds the subscriber (CURRENT_ACCOUNT() on Snowflake, var('dp_subscriber') on DuckDB)
    2. keeps patients with a relationship to the subscriber's commissioner in the entitlement timeline
    3. applies the visibility bound: points are visible up to the END of that relationship
       (maximum end date; open if the patient is still in the sphere)
    4. drops hidden phenotypes and those the subscriber has opted out of (any phenotype, R37). An
       opt-out removes only that phenotype's rows (R40).
    5. status only: closes the point at the departure date with end reason 'departure_of_entity'
       when the relationship ended before the point's own end. The canonical record is unchanged.
    6. replaces the core pseudonym with the key of the subscriber's key set (R39): subscribers in one
       set receive the same keys; a subscriber moved to its own set receives its own.
    7. with filter_presented_by_use enabled, for a subscriber that lists uses: keeps only phenotype
       versions in dp_use_filter, those approved for one of its uses (stage C3).
  `subscriber` (a SQL expression), `apply_optouts` and `use_filter` (true or false forces the use
  filter on or off) are for tests: the models use the defaults.
  lineage_evidence is not presented (decision pending, docs/known-gaps.md). `attributes`, the
  declared attributes packed by the canonical tables (stage F1), is presented as it is.

  `phenotype` (stage F2, generated views in models/phenotypes/): {id, version, attributes: [[name,
  type], ...]}. The view keeps that one phenotype version, filtered inside its own definition (a
  secure view may not push an outer filter down), and gives each attribute as a typed column, after
  the registry columns, in declared order, in place of the packed `attributes`.
#}

{% macro dp_current_subscriber() %}
  {{ return(adapter.dispatch('dp_current_subscriber', 'lds_datapoints')()) }}
{% endmacro %}

{% macro default__dp_current_subscriber() %}'{{ var("dp_subscriber") }}'{% endmacro %}

{% macro snowflake__dp_current_subscriber() %}
  (select subscriber_id from {{ ref('dp_subscribers') }} where account_name = current_account() limit 1)
{% endmacro %}

{# PLACEHOLDER remap. Production uses the LDS mapping table, one key per key set (R39). #}
{% macro dp_remap_key(expr, key_set_expr) %}
  md5(cast({{ expr }} as varchar) || '|' || {{ key_set_expr }} || '|' || '{{ var("dp_key_salt") }}')
{% endmacro %}

{% macro dp_present(type, stream, subscriber=none, apply_optouts=true, use_filter=none, phenotype=none) %}
{%- set who = subscriber if subscriber is not none else dp_current_subscriber() -%}
{%- set filtered = 'sub.is_filtered_by_use' if use_filter is none else ('true' if use_filter else 'false') -%}
{%- set suffix = '' if stream == 'prod' else '_uat' -%}
{%- set bound = dp_visibility_bound(type) -%}
{%- set skip = ['entity_key', 'lineage_evidence'] + (['presumed_end', 'end_reason'] if type == 'status' else []) -%}

with sub as (
  select distinct subscriber_id, commissioner_id, key_set, is_filtered_by_use
  from {{ ref('dp_subscribers') }}
  where subscriber_id = {{ who }}
),
ent as (
  select t.entity_key, max(coalesce(t.end_date, {{ dp_far() }})) as last_end
  from {{ ref('dp_entitlement_timeline') }} t
  join sub on t.commissioner_id = sub.commissioner_id
  group by t.entity_key
),
optouts as (
  select data_point_id from {{ ref('dp_subscription_optouts') }}
  where subscriber_id = {{ who }}{% if not apply_optouts %} and 1 = 0{% endif %}
)
select
  {{ dp_remap_key('c.entity_key', 'sub.key_set') }} as entity_key,
  {%- for col in dp_columns(type) if col not in skip %}
  c.{{ col }},
  {%- endfor %}
  {%- if type == 'status' %}
  case when e.last_end < {{ dp_far() }} and (c.presumed_end is null or c.presumed_end > e.last_end)
       then e.last_end else c.presumed_end end as presumed_end,
  case when e.last_end < {{ dp_far() }} and (c.presumed_end is null or c.presumed_end > e.last_end)
       then 'departure_of_entity' else c.end_reason end as end_reason,
  case when e.last_end < {{ dp_far() }} and (c.presumed_end is null or c.presumed_end > e.last_end)
       then true else false end as departure_closed,
  {%- endif %}
  {%- if phenotype is none %}
  c.attributes,
  {%- endif %}
  c.definition_provenance,
  c.definition_owner,
  c.definition_lifecycle,
  c.definition_role
  {%- if phenotype is not none %}
  {%- for a in phenotype.attributes %},
  {{ dp_attr('c.attributes', a[0], a[1]) }} as {{ a[0] }}
  {%- endfor %}
  {%- endif %}
from {{ ref('dp_canonical_' ~ type ~ suffix) }} c
join ent e on e.entity_key = c.entity_key
cross join sub
where c.definition_visibility = 'visible'
  {%- if phenotype is not none %}
  and c.data_point_id = '{{ phenotype.id }}'
  and c.definition_version = {{ phenotype.version }}
  {%- endif %}
  and {{ bound | replace('measured_at', 'c.measured_at') | replace('presumed_start', 'c.presumed_start') | replace('start_date', 'c.start_date') | replace('window_end', 'c.window_end') | replace('valid_from', 'c.valid_from') }} <= e.last_end
  and c.data_point_id not in (select data_point_id from optouts)
  and (
    not {{ filtered }}
    or exists (
      select 1 from {{ ref('dp_use_filter') }} f
      where f.subscriber_id = sub.subscriber_id
        and f.data_point_id = c.data_point_id
        and f.definition_version = c.definition_version
    )
  )
{% endmacro %}
