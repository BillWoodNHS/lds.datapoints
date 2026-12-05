-- renal.ckd_stage.csds (status, assertions, v1): CKD stage recorded in community services (CSDS)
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
    'stage_1' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_1') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'stage_3a' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_3a') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'stage_3b' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_3b') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'stage_4' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_4') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'stage_5' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_5') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'resolved' as status_value
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_resolved') }} as vs on r.code = vs.code
)

select
  {{ dp_key("'renal.ckd_stage.csds'", 'id') }} as data_point_key,
  'renal.ckd_stage.csds' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"css.contacts","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'renal.ckd_stage' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from coded
