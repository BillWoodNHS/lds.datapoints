-- R37, R40: a subscriber's opt-out hides that phenotype's rows, and nothing else. For every presented
-- type, the presented rows equal what the subscriber would see without opt-outs, less the opted-out
-- phenotypes. Built as sel, whose opt-outs include a shared component (qof.diabetes.gp): the
-- register built from it stays.
{% set types = ['status', 'measurement', 'relational', 'accounting', 'constellation'] %}
with optouts as (
  select data_point_id from {{ ref('dp_subscription_optouts') }}
  where subscriber_id = {{ dp_current_subscriber() }}
)
{%- for t in types %},
shown_{{ t }} as (select * from {{ ref('dp_' ~ t) }}),
all_{{ t }} as (
  select * from ({{ dp_present(t, 'prod', apply_optouts=false) }}) x
  where data_point_id not in (select data_point_id from optouts)
)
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
