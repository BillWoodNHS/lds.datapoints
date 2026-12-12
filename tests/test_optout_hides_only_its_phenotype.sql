-- R37, R40: a subscriber's opt-out hides that phenotype's rows, and nothing else. For every presented
-- type, and for dp_latest (stage F5), the presented rows equal what the subscriber would see without
-- opt-outs, less the opted-out phenotypes. Built as sel, whose opt-outs include a shared component
-- (qof.diabetes.gp): the register built from it stays. In dp_pmi the opted-out phenotype's columns
-- are null, and every other column is as without opt-outs.
{% set types = ['status', 'measurement', 'relational', 'accounting', 'constellation', 'latest'] %}
with optouts as (
  select data_point_id from {{ ref('dp_subscription_optouts') }}
  where subscriber_id = {{ dp_current_subscriber() }}
)
{%- for t in types %},
shown_{{ t }} as (select * from {{ ref('dp_' ~ t) }}),
all_{{ t }} as (
  select * from (
    {%- if t == 'latest' %}{{ dp_present_latest('prod', apply_optouts=false) }}
    {%- else %}{{ dp_present(t, 'prod', apply_optouts=false) }}{% endif %}
  ) x
  where data_point_id not in (select data_point_id from optouts)
)
{%- endfor %},
pmi_all as ({{ dp_present_pmi('prod', apply_optouts=false) }})
{%- for p in dp_pmi_columns()['prod'] %}
{%- for col in p.columns %}
select 'pmi: {{ col }} differs from without opt-outs' as problem, '{{ p.id }}' as data_point_id
from {{ ref('dp_pmi') }} s
join pmi_all a on a.entity_key = s.entity_key
left join optouts o on o.data_point_id = '{{ p.id }}'
where (o.data_point_id is not null and s.{{ col }} is not null)
   or (o.data_point_id is null
       and coalesce(cast(s.{{ col }} as varchar), '~') <> coalesce(cast(a.{{ col }} as varchar), '~'))
union all
{%- endfor %}
{%- endfor %}
{%- for t in types %}
select '{{ t }}: shown but opted out' as problem, data_point_id
from shown_{{ t }} where data_point_id in (select data_point_id from optouts)
union all
select '{{ t }}: hidden but not opted out' as problem, data_point_id
from (select * from all_{{ t }} except select * from shown_{{ t }}) d
union all
{%- endfor %}
select 'sel: the register built from an opted-out component is missing' as problem, 'qof.diabetes.register'
where {{ dp_current_subscriber() }} = 'sel'
  and not exists (select 1 from shown_status where data_point_id = 'qof.diabetes.register')
union all
select 'sel: the opted-out PMI column would be empty anyway, so this test proves nothing' as problem, 'qof.diabetes.gp'
where {{ dp_current_subscriber() }} = 'sel'
  and not exists (select 1 from pmi_all where qof_diabetes_gp__value is not null)
