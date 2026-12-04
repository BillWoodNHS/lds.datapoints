-- demographics.deceased.apc (status, assertions, v1): admitted care spells discharged with method 4 (patient died).
-- Reads current state only, so a withdrawn record simply disappears (status-endings.md, section 3.5).
with rows_ as (
  select
    s.id,
    s.patient_id,
    cast(s.discharge_date as date) as d,
    cast(s.discharge_date as date) as rec_date,
    cast(s.loaded_at as timestamp) as loaded_at
  from {{ source('sus', 'apc_spells') }} as s
  where cast(s.discharge_method as varchar) = '4'
)

select
  {{ dp_key("'demographics.deceased.apc'", 'id') }} as data_point_key,
  'demographics.deceased.apc' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"sus.apc_spells","keys":["' || id || '"]}]]' as lineage_evidence,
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
