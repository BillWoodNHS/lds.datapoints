-- demographics.deceased.pds (status, assertions, v1): date of death in the PDS commissioning data.
-- Reads current state only, so a withdrawn record simply disappears (status-endings.md, section 3.5).
with rows_ as (
  select
    p.patient_id as id,
    p.patient_id,
    cast(p.date_of_death as date) as d,
    cast(p.date_of_death as date) as rec_date,
    cast(p.loaded_at as timestamp) as loaded_at
  from {{ source('pds', 'person') }} as p
  where p.date_of_death is not null
)

select
  {{ dp_key("'demographics.deceased.pds'", 'id') }} as data_point_key,
  'demographics.deceased.pds' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"pds.person","keys":["' || id || '"]}]]' as lineage_evidence,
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
