-- renal.ckd_register.gp (status, assertions, v2): CKD stage 3 to 5 in GP records (OLIDS)
-- One row per evidencing record; the engine builds the periods (docs/design/status-endings.md).
-- v2 (stage F3 worked example, R47, R52): a record with no clinical date is dated by its entry date
-- and marked inferred, and each record carries the attributes ckd_stage and recorded_on (taken from
-- the record that starts a period) and resolution_code (taken from the record that ends it).
with rows_ as (
  select
    o.id,
    o.patient_id,
    cast(o.recorded_date as date) as rec_date,
    cast(o.loaded_at as timestamp) as loaded_at,
    cast(o.snomed_code as varchar) as code,
    coalesce(cast(o.clinical_effective_date as date), cast(o.recorded_date as date)) as d,
    case when o.clinical_effective_date is null then 'inferred' else 'observed' end as derivation
  from {{ source('olids', 'observation') }} as o
),

coded as (
  select
    r.*,
    'ckd' as status_value,
    '3a' as ckd_stage
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_3a') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'ckd' as status_value,
    '3b' as ckd_stage
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_3b') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'ckd' as status_value,
    '4' as ckd_stage
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_4') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'ckd' as status_value,
    '5' as ckd_stage
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_stage_5') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'resolved' as status_value,
    cast(null as varchar) as ckd_stage
  from rows_ as r
  inner join {{ dp_value_set('renal.ckd_resolved') }} as vs on r.code = vs.code
)

select
  {{ dp_key("'renal.ckd_register.gp'", 'id') }} as data_point_key,
  'renal.ckd_register.gp' as data_point_id,
  2 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  derivation,
  cast(null as double) as confidence,
  '[[{"ref":"olids.observation","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'renal.ckd_register' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags,
  ckd_stage,
  rec_date as recorded_on,
  case when status_value = 'resolved' then code end as resolution_code
from coded
