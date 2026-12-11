-- Stage F3 worked example (docs/design/phenotype-views.md section 4, R47): renal.ckd_stage.gp v2 as
-- each subscriber sees it, in its own view and in the per-type view. The closure rules for a period
-- the departure did NOT close: p2 left NEL on 2022-12-31; their stage 3a period ended on 2022-06-01,
-- before that, by a resolution entered on 2023-01-15. NEL sees the period and its ending_code, but
-- ending_recorded_at (a timestamp later than NEL's closure date) is null. p3's period, which the
-- departure closed, has both end attributes null. SEL sees p2 and p3 whole. Empty = pass.
{% set cols = "entity_key, status_value, presumed_start, presumed_end, end_reason, departure_closed, ending_code, ending_recorded_at" %}
with own_view as (
  select {{ cols }} from {{ ref('dp_renal_ckd_stage_gp_uat') }}
),
per_type as (
  select
    entity_key, status_value, presumed_start, presumed_end, end_reason, departure_closed,
    {{ dp_attr('attributes', 'ending_code', 'varchar') }} as ending_code,
    {{ dp_attr('attributes', 'ending_recorded_at', 'timestamp') }} as ending_recorded_at
  from {{ ref('dp_status_uat') }}
  where data_point_id = 'renal.ckd_stage.gp' and definition_version = 2
),
expected as (
  select {{ dp_remap_key('e.entity_key', 'k.key_set') }} as entity_key, status_value, presumed_start,
         presumed_end, end_reason, departure_closed, ending_code, ending_recorded_at
  from {{ ref('expected_ckd_stage_gp_view') }} e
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
