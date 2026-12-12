-- social.homeless.gp (status, assertions, v2): homelessness recorded in GP records (OLIDS)
-- v2 (R77): a housed record ends the period (a terminal value); it no longer expires.
-- One row per evidencing record; the engine builds the periods (docs/design/status-endings.md).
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
    'homeless' as status_value
  from rows_ as r
  inner join {{ dp_value_set('social.homeless') }} as vs on r.code = vs.code

  union all

  select
    r.*,
    'housed' as status_value
  from rows_ as r
  inner join {{ dp_value_set('social.housed') }} as vs on r.code = vs.code
)

select
  {{ dp_key("'social.homeless.gp'", 'id') }} as data_point_key,
  'social.homeless.gp' as data_point_id,
  2 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"olids.observation","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,
  'social.homeless' as status_group,
  status_value,
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from coded
