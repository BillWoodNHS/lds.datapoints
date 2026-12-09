-- pds.registered_practice (relational, v1): patient is registered with practice (dated history from PDS).
select
  {{ dp_key("'pds.registered_practice'", 'patient_id', 'practice_code', 'cast(start_date as varchar)') }}
    as data_point_key,
  'pds.registered_practice' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"pds.patient_practice_history","keys":["'
  || patient_id || '|' || practice_code || '|' || cast(start_date as varchar)
  || '"]}]]' as lineage_evidence,
  cast(start_date as timestamp) as lds_first_seen,
  'practice' as target_entity_type,
  practice_code as target_entity_key,
  'registered_with' as relationship_type,
  cast(start_date as date) as start_date,
  cast(end_date as date) as end_date
from {{ source('pds', 'patient_practice_history') }}
