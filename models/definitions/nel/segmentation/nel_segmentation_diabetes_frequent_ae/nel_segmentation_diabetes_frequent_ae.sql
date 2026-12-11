-- nel.segmentation.diabetes_frequent_ae (constellation, v1), owner NEL: an open diabetes register status together with
-- two or more A&E attendances in the last 12 months. Combines two other data points, so both are ref()'d.
-- The A&E count is a period (stage F4): the one still holding at the end of the as-of date has
-- valid_to null; no row means no attendances.
select
  {{ dp_key("'nel.segmentation.diabetes_frequent_ae'", 'st.entity_key') }} as data_point_key,
  'nel.segmentation.diabetes_frequent_ae' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  st.entity_key,
  'inferred' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"qof.diabetes.register","keys":["' || st.data_point_key || '"]},'
  || '{"ref":"urgent_care.ae_attendances_12m","keys":["' || ae.data_point_key || '"]}]]' as lineage_evidence,
  cast(greatest(st.lds_first_seen, ae.lds_first_seen) as timestamp) as lds_first_seen,
  'flag' as result_kind,
  'diabetes_with_frequent_ae' as result_value,
  cast(null as double) as result_score,
  cast('{{ var("dp_as_of_date") }}' as date) as valid_from,
  cast(null as date) as valid_to
from {{ ref('qof_diabetes_register') }} as st
inner join {{ ref('urgent_care_ae_attendances_12m__periods') }} as ae on st.entity_key = ae.entity_key
where
  st.presumed_end is null
  and ae.valid_to is null
  and ae.tally_value >= 2
