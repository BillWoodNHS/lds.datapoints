-- Stage F3 worked example (docs/design/phenotype-views.md section 4, R47): renal.ckd_register.gp v2
-- as each subscriber sees it, in its own view and in the per-type view (attributes unpacked). p3
-- left NEL on 2023-06-30 for SEL. NEL sees p3's period closed at departure: resolution_code (take
-- end) is null, because the record that ended the period is after the departure, and recorded_on
-- is null, because the record was entered on 2023-09-15, after NEL's closure date. SEL sees the
-- whole period. p2 left NEL on 2022-12-31, after their period ended (2022-06-01): NEL sees it whole,
-- resolution_code included, though the resolution was entered after the departure (OQ63). Keys are
-- remapped per subscriber. Empty = pass.
{% set cols = "entity_key, derivation, presumed_start, presumed_end, end_reason, departure_closed, ckd_stage, recorded_on, resolution_code" %}
with own_view as (
  select {{ cols }} from {{ ref('dp_renal_ckd_register_gp_uat') }}
),
per_type as (
  select
    entity_key, derivation, presumed_start, presumed_end, end_reason, departure_closed,
    {{ dp_attr('attributes', 'ckd_stage', 'varchar') }} as ckd_stage,
    {{ dp_attr('attributes', 'recorded_on', 'date') }} as recorded_on,
    {{ dp_attr('attributes', 'resolution_code', 'varchar') }} as resolution_code
  from {{ ref('dp_status_uat') }}
  where data_point_id = 'renal.ckd_register.gp' and definition_version = 2
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key, derivation, presumed_start,
         presumed_end, end_reason, departure_closed, ckd_stage, recorded_on, resolution_code
  from {{ ref('expected_ckd_register_gp_view') }} e
  cross join (select distinct key_set from {{ ref('dp_subscribers') }} where subscriber_id = {{ dp_current_subscriber() }}) k
  where e.subscriber_id = {{ dp_current_subscriber() }}
),
checks as (
  select 'own view: unexpected' as problem, * from (select * from own_view except select * from expected) as x
  union all
  select 'own view: missing', * from (select * from expected except select * from own_view) as x
  union all
  select 'per-type view: unexpected', * from (select * from per_type except select * from expected) as x
  union all
  select 'per-type view: missing', * from (select * from expected except select * from per_type) as x
)
select problem, entity_key from checks
