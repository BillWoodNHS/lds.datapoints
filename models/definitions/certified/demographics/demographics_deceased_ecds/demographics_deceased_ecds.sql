-- demographics.deceased.ecds (status, assertions, v1): died in an A&E department (ECDS discharge status)
-- One row per evidencing record; the engine builds the periods (docs/design/status-endings.md).
with rows_ as (
  select
    a.id,
    a.patient_id,
    cast(a.arrival_date as date) as d,
    cast(a.arrival_date as date) as rec_date,
    cast(a.loaded_at as timestamp) as loaded_at,
    cast(a.discharge_status as varchar) as code
  from {{ source('ecds', 'attendances') }} as a
),

coded as (
  select
    r.*,
    'deceased' as status_value
  from rows_ as r
  inner join {{ dp_value_set('demographics.death_ecds') }} as vs on r.code = vs.code
)

select
  {{ dp_key("'demographics.deceased.ecds'", 'id') }} as data_point_key,
  'demographics.deceased.ecds' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"ecds.attendances","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'demographics.deceased' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from coded
