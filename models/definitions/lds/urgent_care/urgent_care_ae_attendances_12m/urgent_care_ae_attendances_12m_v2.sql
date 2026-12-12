-- urgent_care.ae_attendances_12m (accounting, v2, draft): A&E attendances in the past 12 months.
-- One row per attendance (an event). The engine builds the periods over which the number of
-- attendances in the past 12 months is the same (docs/design/accounting-periods.md, stage F4).
-- ECDS gives an arrival date only: the event is at midnight of that date.
select
  {{ dp_key("'urgent_care.ae_attendances_12m'", 'id') }} as data_point_key,
  'urgent_care.ae_attendances_12m' as data_point_id,
  2 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"ecds.attendances","keys":["' || id || '"]}]]' as lineage_evidence,
  cast(loaded_at as timestamp) as lds_first_seen,
  cast(cast(arrival_date as date) as timestamp) as event_at,
  cast(null as double) as event_amount
from {{ source('ecds', 'attendances') }}
-- Incremental (docs/design/accounting-at-scale.md): only the rows loaded since the last build. The
-- engine keeps every event in urgent_care_ae_attendances_12m_v2__events and rebuilds the periods of
-- the patients they touch. A full refresh reads everything.
where loaded_at >= {{ dp_since() }}
