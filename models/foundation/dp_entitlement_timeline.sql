{#
  When is each patient in each commissioner's sphere?  Sphere = registered with a practice in the ICB OR resident in an LSOA in the ICB,
  both from the dated PDS commissioning histories, mapped to ICBs with the CURRENT practice-to-ICB and LSOA-to-ICB mappings.
  Overlapping and adjacent periods are merged per patient and commissioner. Open end = still in the sphere.
#}
{% set rel_sql %}
  select p.patient_id as entity_key, m.icb_code as commissioner_id,
         cast(p.start_date as date) as start_date, cast(p.end_date as date) as end_date
  from {{ source('pds', 'patient_practice_history') }} p
  join {{ source('reference', 'practice_icb') }} m on m.practice_code = p.practice_code
  union all
  select l.patient_id, m.icb_code, cast(l.start_date as date), cast(l.end_date as date)
  from {{ source('pds', 'patient_lsoa_history') }} l
  join {{ source('reference', 'lsoa_icb') }} m on m.lsoa_code = l.lsoa_code
{% endset %}
{{ dp_merge_intervals(rel_sql, 'entity_key, commissioner_id') }}
