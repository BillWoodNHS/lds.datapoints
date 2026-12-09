-- renal.ckd_register.apc (status, assertions, v1): CKD stage 3 to 5 coded in admitted care (SUS APC)
-- One row per evidencing record; the engine builds the periods (docs/design/status-endings.md).
with rows_ as (
  select
    s.id,
    s.patient_id,
    cast(s.admission_date as date) as d,
    cast(s.admission_date as date) as rec_date,
    cast(s.loaded_at as timestamp) as loaded_at,
    cast(s.primary_diagnosis_icd10 as varchar) as code
  from {{ source('sus', 'apc_spells') }} as s
),

coded as (
  select
    r.*,
    'ckd' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_icd10') }} as vs on r.code = vs.code
)

select
  {{ dp_key("'renal.ckd_register.apc'", 'id') }} as data_point_key,
  'renal.ckd_register.apc' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"sus.apc_spells","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'renal.ckd_register' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from coded
