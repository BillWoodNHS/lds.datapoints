-- lifestyle.smoking.csds (status, assertions, v1): smoking status recorded in community services (CSDS)
-- One row per evidencing record; the engine builds the periods (docs/design/status-endings.md).
with rows_ as (
  select
    c.id,
    c.patient_id,
    cast(c.contact_date as date) as d,
    cast(c.contact_date as date) as rec_date,
    cast(c.loaded_at as timestamp) as loaded_at,
    cast(c.snomed_code as varchar) as code
  from {{ source('css', 'contacts') }} as c
),

coded as (
  select
    r.*,
    'current_smoker' as status_value
  from rows_ as r
  inner join {{ dp_value_set('lifestyle.smoking_current') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'ex_smoker' as status_value
  from rows_ as r
  inner join {{ dp_value_set('lifestyle.smoking_ex') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'never_smoked' as status_value
  from rows_ as r
  inner join {{ dp_value_set('lifestyle.smoking_never') }} as vs on r.code = vs.code
)

select
  {{ dp_key("'lifestyle.smoking.csds'", 'id') }} as data_point_key,
  'lifestyle.smoking.csds' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"css.contacts","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'lifestyle.smoking' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from coded
