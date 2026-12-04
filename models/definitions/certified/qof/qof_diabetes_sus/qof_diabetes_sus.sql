-- qof.diabetes.sus (status, v1): diabetes evidenced by a hospital spell with an E10-E14 primary diagnosis (SUS).
-- Hospital data has no resolution event, so the period is open from the first spell.
with spells as (
  select
    id,
    patient_id,
    cast(admission_date as date) as d,
    cast(loaded_at as timestamp) as loaded_at
  from {{ source('sus', 'apc_spells') }}
  where substr(primary_diagnosis_icd10, 1, 3) in ('E10', 'E11', 'E12', 'E13', 'E14')
)

select
  {{ dp_key("'qof.diabetes.sus'", 'patient_id', 'cast(min(d) as varchar)') }} as data_point_key,
  'qof.diabetes.sus' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  {{ dp_lineage_json('sus.apc_spells', 'id') }} as lineage_evidence,
  cast(min(loaded_at) as timestamp) as lds_first_seen,
  'diabetes' as status_group,
  'register' as status_value,
  min(d) as clinically_first_dated,
  min(d) as recorded_date,
  min(d) as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from spells
group by patient_id
