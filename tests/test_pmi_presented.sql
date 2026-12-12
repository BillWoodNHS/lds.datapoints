-- Stage F5, R51: dp_pmi, as the subscriber built (nel or sel) sees it: one row per current patient,
-- built only from the latest data points. The CKD register is null for p2 and p3 (sel): their latest
-- period has ended, and the PMI is current state only. qof.diabetes.gp is null for every sel patient
-- (sel opts out) and shown for nel's. p4 (nel) has no register period: those columns are null. p2
-- (sel) has no A&E period holding: its count is 0, not null (no period means zero). p26 (dead) has no
-- row. Each patient's practice on the as-of date comes from pds.registered_practice (many_to_one,
-- R59): p2's is B001, since joining SEL.
{% set cols = "entity_key, clinical_body_weight__value_number, clinical_body_weight__value_unit, clinical_body_weight__valid_from, pds_registered_practice__value, pds_registered_practice__valid_from, qof_diabetes_gp__value, qof_diabetes_register__value, qof_diabetes_register__valid_from, renal_ckd_register__value, renal_ckd_register__valid_from, urgent_care_ae_attendances_12m__value_number, urgent_care_ae_attendances_12m__valid_from" %}
with actual as (
  select entity_key,
         round(clinical_body_weight__value_number, 6) as clinical_body_weight__value_number,
         clinical_body_weight__value_unit,
         cast(clinical_body_weight__valid_from as date) as clinical_body_weight__valid_from,
         pds_registered_practice__value,
         cast(pds_registered_practice__valid_from as date) as pds_registered_practice__valid_from,
         qof_diabetes_gp__value,
         qof_diabetes_register__value,
         cast(qof_diabetes_register__valid_from as date) as qof_diabetes_register__valid_from,
         renal_ckd_register__value,
         cast(renal_ckd_register__valid_from as date) as renal_ckd_register__valid_from,
         urgent_care_ae_attendances_12m__value_number,
         cast(urgent_care_ae_attendances_12m__valid_from as date) as urgent_care_ae_attendances_12m__valid_from
  from {{ ref('dp_pmi') }}
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key,
         {{ cols | replace('entity_key, ', '') }}
  from {{ ref('expected_pmi_presented') }} e
  cross join (select distinct key_set from {{ ref('dp_subscribers') }} where subscriber_id = {{ dp_current_subscriber() }}) k
  where e.subscriber_id = {{ dp_current_subscriber() }}
)
select 'unexpected' as problem, * from (select {{ cols }} from actual except select {{ cols }} from expected) a
union all
select 'missing' as problem, * from (select {{ cols }} from expected except select {{ cols }} from actual) e
