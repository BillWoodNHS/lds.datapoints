-- urgent_care.ae_attendances_12m (accounting, v1): A&E attendances in the 12 months to the as-of date.
{% set as_of = "cast('" ~ var('dp_as_of_date') ~ "' as date)" %}
with att as (
  select
    id,
    patient_id,
    cast(arrival_date as date) as d,
    cast(loaded_at as timestamp) as loaded_at
  from {{ source('ecds', 'attendances') }}
)

select
  {{ dp_key("'urgent_care.ae_attendances_12m'", 'patient_id', "cast(" ~ as_of ~ " as varchar)") }} as data_point_key,
  'urgent_care.ae_attendances_12m' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  {{ dp_lineage_json('ecds.attendances', 'id') }} as lineage_evidence,
  cast(min(loaded_at) as timestamp) as lds_first_seen,
  'ae_attendances_12m' as measure,
  cast({{ dbt.dateadd('year', -1, as_of) }} as date) as window_start,
  {{ as_of }} as window_end,
  cast(count(*) as double) as tally_value,
  'attendances' as tally_unit
from att
where d > cast({{ dbt.dateadd('year', -1, as_of) }} as date) and d <= {{ as_of }}
group by patient_id
