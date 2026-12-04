-- qof.diabetes.gp (status, v1): diabetes register status evidenced in GP records (OLIDS).
-- A diagnosis code starts a period; the next resolved code after it ends the period (regression).
with obs as (
  select
    o.id,
    o.patient_id,
    o.snomed_code,
    cast(o.clinical_effective_date as date) as d,
    cast(o.recorded_date as date) as rec_date,
    cast(o.loaded_at as timestamp) as loaded_at
  from {{ source('olids', 'observation') }} as o
),

dx as (
  select obs.* from obs
  inner join {{ dp_value_set('qof.diabetes_dx') }} as vs
    on cast(obs.snomed_code as varchar) = vs.code
),

res as (
  select obs.* from obs
  inner join {{ dp_value_set('qof.diabetes_resolved') }} as vs
    on cast(obs.snomed_code as varchar) = vs.code
),

paired as (
  select
    dx.*,
    (
      select min(r.d) from res as r
      where r.patient_id = dx.patient_id and r.d > dx.d
    ) as end_d
  from dx
)

select
  {{ dp_key("'qof.diabetes.gp'", 'patient_id', 'cast(min(d) as varchar)') }} as data_point_key,
  'qof.diabetes.gp' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  {{ dp_lineage_json('olids.observation', 'id') }} as lineage_evidence,
  cast(min(loaded_at) as timestamp) as lds_first_seen,
  'diabetes' as status_group,
  'register' as status_value,
  min(d) as clinically_first_dated,
  min(rec_date) as recorded_date,
  min(d) as presumed_start,
  end_d as presumed_end,
  case when end_d is not null then 'regression' end as end_reason,
  false as has_quality_flags
from paired
group by patient_id, end_d
