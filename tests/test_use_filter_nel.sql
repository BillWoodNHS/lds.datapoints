-- Stage C3: NEL's agreement permits planning and analysis (governance/subscribers.yml). With the use
-- filter on (forced here: filter_presented_by_use starts off), NEL sees only the phenotypes in
-- seeds/expected/expected_nel_use_filter.csv: the QOF diabetes phenotypes the London CDG approved at
-- level 3 that hold rows for NEL. Its own constellation (level 2, exploratory) and unapproved ones go.
{% set types = ['status', 'measurement', 'relational', 'accounting', 'constellation'] %}
with actual as (
  {%- for t in types %}
  select distinct data_point_id from ({{ dp_present(t, 'prod', "'nel'", use_filter=true) }}) x{{ loop.index }}
  {%- if not loop.last %}
  union
  {%- endif %}
  {%- endfor %}
),
expected as (select data_point_id from {{ ref('expected_nel_use_filter') }})
select 'unexpected' as problem, data_point_id from (select * from actual except select * from expected) a
union all
select 'missing' as problem, data_point_id from (select * from expected except select * from actual) b
