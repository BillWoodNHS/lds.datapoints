-- qof.diabetes.css (status, v1): diabetes evidenced by a community services contact coded with the QOF diabetes value set.
with contacts as (
  select
    c.id,
    c.patient_id,
    cast(c.contact_date as date) as d,
    cast(c.loaded_at as timestamp) as loaded_at
  from {{ source('css', 'contacts') }} as c
  inner join {{ source('reference', 'value_sets') }} as v
    on v.code = cast(c.snomed_code as varchar) and v.value_set = 'qof_diabetes' and v.kind = 'dx'
)

select
  {{ dp_key("'qof.diabetes.css'", 'patient_id', 'cast(min(d) as varchar)') }} as data_point_key,
  'qof.diabetes.css' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  {{ dp_lineage_json('css.contacts', 'id') }} as lineage_evidence,
  cast(min(loaded_at) as timestamp) as lds_first_seen,
  'diabetes' as status_group,
  'register' as status_value,
  min(d) as clinically_first_dated,
  min(d) as recorded_date,
  min(d) as presumed_start,
  cast(null as date) as presumed_end,
  cast(null as varchar) as end_reason
from contacts
group by patient_id
