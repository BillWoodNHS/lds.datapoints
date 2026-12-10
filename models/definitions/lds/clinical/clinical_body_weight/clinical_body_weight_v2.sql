-- clinical.body_weight (measurement, v2): body weight, originals kept, standardised to kg (UCUM kg).
-- v2 adds the attribute is_converted_from_imperial (stage F1 worked example).
select
  {{ dp_key("'clinical.body_weight'", 'patient_id', 'id') }} as data_point_key,
  'clinical.body_weight' as data_point_id,
  2 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"olids.observation","keys":["' || cast(id as varchar) || '"]}]]' as lineage_evidence,
  cast(loaded_at as timestamp) as lds_first_seen,
  'body_weight' as measurement_type,
  cast(result_value as double) as original_value,
  result_unit as original_unit,
  case result_unit
    when 'kg' then cast(result_value as double)
    when 'lb' then cast(result_value as double) * 0.45359237
  end as std_value,
  'kg' as std_unit,
  cast(null as double) as numerator,
  cast(null as double) as denominator,
  cast(null as double) as multiplier,
  cast(clinical_effective_date as timestamp) as measured_at,
  cast(recorded_date as timestamp) as recorded_at,
  cast(null as varchar) as measuring_clinician,
  cast(null as varchar) as measuring_organisation,
  result_unit = 'lb' as is_converted_from_imperial
from {{ source('olids', 'observation') }}
where
  cast(snomed_code as varchar) = '27113001'
  and result_unit in ('kg', 'lb')
