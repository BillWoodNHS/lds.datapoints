{#
  When is each patient in each commissioner's sphere?  Sphere = registered with a practice in the ICB OR resident in the ICB's area,
  both from the dated PDS commissioning histories. Practices map to ICBs with the CURRENT practice-to-ICB mapping; residence takes the
  commissioner PDS derives from the postcode, until an LSOA-to-ICB mapping is established (R83).
  Overlapping and adjacent periods are merged per patient and commissioner. Open end = still in the sphere.
#}
{% set rel_sql %}
  select p.patient_id as entity_key, m.icb_code as commissioner_id,
         cast(p.start_date as date) as start_date, cast(p.end_date as date) as end_date
  from {{ source('pds', 'patient_practice_history') }} p
  join {{ source('reference', 'practice_icb') }} m on m.practice_code = p.practice_code
  union all
  select l.patient_id, l.commissioner_code, cast(l.start_date as date), cast(l.end_date as date)
  from {{ source('pds', 'patient_lsoa_history') }} l
{% endset %}
{{ dp_merge_intervals(rel_sql, 'entity_key, commissioner_id') }}
