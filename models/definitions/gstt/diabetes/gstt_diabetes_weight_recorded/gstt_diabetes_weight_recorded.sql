-- gstt.diabetes.weight_recorded (constellation, v1), owner GSTT, a provider: the worked example of a
-- phenotype owned by a partner organisation that is not an ICB (R34). Patients on the diabetes
-- register (open) with a body weight recorded since they joined it; the latest weight is the
-- evidence. Both inputs are ref()'d and listed in meta.dp.inputs.
with weights as (
  select
    dm.entity_key,
    dm.data_point_key as register_key,
    dm.lds_first_seen as register_seen,
    bw.data_point_key as weight_key,
    bw.lds_first_seen as weight_seen,
    row_number() over (
      partition by dm.entity_key order by bw.measured_at desc, bw.data_point_key asc
    ) as recency
  from {{ ref('qof_diabetes_register') }} as dm
  inner join {{ ref('clinical_body_weight') }} as bw
    on dm.entity_key = bw.entity_key and dm.presumed_start <= bw.measured_at
  where dm.presumed_end is null
)

select
  {{ dp_key("'gstt.diabetes.weight_recorded'", 'entity_key') }} as data_point_key,
  'gstt.diabetes.weight_recorded' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  entity_key,
  'inferred' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"qof.diabetes.register","keys":["' || register_key || '"]},'
  || '{"ref":"clinical.body_weight","keys":["' || weight_key || '"]}]]' as lineage_evidence,
  cast(greatest(register_seen, weight_seen) as timestamp) as lds_first_seen,
  'flag' as result_kind,
  'diabetes_weight_recorded' as result_value,
  cast(null as double) as result_score,
  cast('{{ var("dp_as_of_date") }}' as date) as valid_from,
  cast(null as date) as valid_to
from weights
where recency = 1
