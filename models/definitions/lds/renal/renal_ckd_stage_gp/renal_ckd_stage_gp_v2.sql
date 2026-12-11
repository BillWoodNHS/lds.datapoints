-- renal.ckd_stage.gp (status, assertions, v2): CKD stage recorded in GP records (OLIDS)
-- One row per evidencing record; the engine builds the periods (docs/design/status-endings.md).
-- v2 (stage F3 worked example, R47): ending_code, taken from the record that ended each stage
-- period: the next stage's code (progression or regression) or the resolution's; and
-- ending_recorded_at, when that record was entered (a timestamp, for the closure rule on dates).
with rows_ as (
  select
    o.id,
    o.patient_id,
    cast(o.clinical_effective_date as date) as d,
    cast(o.recorded_date as date) as rec_date,
    cast(o.loaded_at as timestamp) as loaded_at,
    cast(o.snomed_code as varchar) as code
  from {{ source('olids', 'observation') }} as o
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
  {{ dp_key("'renal.ckd_stage.gp'", 'id') }} as data_point_key,
  'renal.ckd_stage.gp' as data_point_id,
  2 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"olids.observation","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'renal.ckd_stage' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags,
  code as ending_code,
  cast(rec_date as timestamp) as ending_recorded_at
from coded
