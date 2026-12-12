{#
  Latest data points and the PMI, as a subscriber sees them (stage F5, R49 to R51;
  docs/design/phenotype-views.md, sections 6 and 7).

  dp_present_latest(stream): dp_canonical_latest[_uat] for the subscriber's current patients
  (dp_canonical_current_patients[_uat]: in its commissioner's sphere at the as-of date and alive). The same
  rules as dp_present: visible phenotypes only, none the subscriber opted out of (R37, R40), the use
  filter where it applies, and the key remapped to the subscriber's key set (R39). No departure
  closure and no visibility bound apply: no current patient has departed.

  dp_present_pmi(stream): one row per current patient, with the columns of dp_canonical_pmi_current
  [_uat]. A promoted phenotype the subscriber opted out of, or may not see under the use filter, is
  null in every one of its columns (dp_pmi_columns(), generated). An accounting column of a current
  patient with no period holding shows a count of zero, with the measure and unit (`fill`): no period
  means zero (contracts.yml).

  `subscriber`, `apply_optouts` and `use_filter` are for tests, as in dp_present.
#}

{% macro dp__latest_ctes(who, apply_optouts, suffix) %}
sub as (
  select distinct subscriber_id, commissioner_id, key_set, is_filtered_by_use
  from {{ ref('dp_subscribers') }}
  where subscriber_id = {{ who }}
),
cur as (
  select distinct c.entity_key
  from {{ ref('dp_canonical_current_patients' ~ suffix) }} c
  join sub on c.commissioner_id = sub.commissioner_id
),
optouts as (
  select data_point_id from {{ ref('dp_subscription_optouts') }}
  where subscriber_id = {{ who }}{% if not apply_optouts %} and 1 = 0{% endif %}
)
{% endmacro %}

{#- whether the subscriber may see a phenotype version: not opted out, and the use filter -#}
{% macro dp__may_see(filtered, id_expr, version_expr) -%}
{{ id_expr }} not in (select data_point_id from optouts)
    and (
      not {{ filtered }}
      or exists (
        select 1 from {{ ref('dp_use_filter') }} f
        where f.subscriber_id = sub.subscriber_id
          and f.data_point_id = {{ id_expr }}
          and f.definition_version = {{ version_expr }}
      )
    )
{%- endmacro %}

{% macro dp_present_latest(stream, subscriber=none, apply_optouts=true, use_filter=none) %}
{%- set who = subscriber if subscriber is not none else dp_current_subscriber() -%}
{%- set filtered = 'sub.is_filtered_by_use' if use_filter is none else ('true' if use_filter else 'false') -%}
{%- set suffix = '' if stream == 'prod' else '_uat' -%}
with {{ dp__latest_ctes(who, apply_optouts, suffix) }}
select
  {{ dp_remap_key('c.entity_key', 'sub.key_set') }} as entity_key,
  c.data_point_key,
  c.data_point_type,
  c.data_point_id,
  c.definition_version,
  c.entity_type,
  c.derivation,
  c.confidence,
  c.lds_first_seen,
  c.value_kind,
  c.value,
  c.value_number,
  c.value_unit,
  c.valid_from,
  c.valid_to,
  c.attributes,
  c.definition_provenance,
  c.definition_owner,
  c.definition_lifecycle,
  c.definition_role
from {{ ref('dp_canonical_latest' ~ suffix) }} c
join cur on cur.entity_key = c.entity_key
cross join sub
where c.entity_type = 'patient'
  and c.definition_visibility = 'visible'
  and {{ dp__may_see(filtered, 'c.data_point_id', 'c.definition_version') }}
{% endmacro %}

{% macro dp_present_pmi(stream, subscriber=none, apply_optouts=true, use_filter=none) %}
{%- set who = subscriber if subscriber is not none else dp_current_subscriber() -%}
{%- set filtered = 'sub.is_filtered_by_use' if use_filter is none else ('true' if use_filter else 'false') -%}
{%- set suffix = '' if stream == 'prod' else '_uat' -%}
{%- set promoted = dp_pmi_columns()[stream] -%}
with {{ dp__latest_ctes(who, apply_optouts, suffix) }}
{%- if promoted %},
{#- which promoted phenotype versions the subscriber may see, worked out in WHERE clauses: Snowflake
    allows IN and EXISTS subqueries only there, not in the select list -#}
promoted as (
  {%- for p in promoted %}
  select '{{ p.id }}' as data_point_id, {{ p.version }} as definition_version{% if not loop.last %}
  union all{% endif %}
  {%- endfor %}
),
seen as (
  select p.data_point_id, p.definition_version
  from promoted p
  cross join sub
  where {{ dp__may_see(filtered, 'p.data_point_id', 'p.definition_version') }}
),
may_see as (
  select
    {%- for p in promoted %}
    max(case when data_point_id = '{{ p.id }}' and definition_version = {{ p.version }} then 1 else 0 end) as see_{{ loop.index }}{% if not loop.last %},{% endif %}
    {%- endfor %}
  from seen
)
{%- endif %}
select
  {{ dp_remap_key('cur.entity_key', 'sub.key_set') }} as entity_key
  {%- for p in promoted %}
  {%- set i = loop.index %}
  {%- for col in p.columns %},
  case when ms.see_{{ i }} = 1
    then {% if col in p.fill %}coalesce(pmi.{{ col }}, {{ p.fill[col] }}){% else %}pmi.{{ col }}{% endif %} end as {{ col }}
  {%- endfor %}
  {%- endfor %}
from cur
cross join sub
{%- if promoted %}
cross join may_see ms
{%- endif %}
left join {{ ref('dp_canonical_pmi_current' ~ suffix) }} pmi on pmi.entity_key = cur.entity_key
{% endmacro %}
