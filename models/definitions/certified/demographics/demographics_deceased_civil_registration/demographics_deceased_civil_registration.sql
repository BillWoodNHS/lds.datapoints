-- demographics.deceased.civil_registration (status, assertions, v1): deaths registered with the civil registration service.
-- Reads current state only, so a withdrawn record simply disappears (status-endings.md, section 3.5).
with rows_ as (
  select
    r.id,
    r.patient_id,
    cast(r.date_of_death as date) as d,
    cast(r.registration_date as date) as rec_date,
    cast(r.loaded_at as timestamp) as loaded_at
  from {{ source('civil_registration', 'deaths') }} as r
)

select
  {{ dp_key("'demographics.deceased.civil_registration'", 'id') }} as data_point_key,
  'demographics.deceased.civil_registration' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"civil_registration.deaths","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'demographics.deceased' as status_group,
  'deceased' as status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from rows_
