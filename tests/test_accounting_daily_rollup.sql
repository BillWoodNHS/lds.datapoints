-- The daily roll-up pattern (docs/authoring-guide.md, "Accounting points"): emitting one row per
-- patient per day, with `tally: sum` and `event_amount` the day's count, gives the same periods as
-- one row per event. Periods change only on dates when events are dated, so nothing is lost.
-- Built here over the worked example's events (urgent_care.ae_attendances_12m), where p7 has two
-- attendances on one day. Lineage differs in form only: one evidence set per day, holding that
-- day's records, in place of one per record.
{% set cols = "entity_key, valid_from, valid_to, tally_value, derivation, lds_first_seen" %}
{% set rolled_up %}
select
  {{ dp_key("'urgent_care.ae_attendances_12m'", 'entity_key', 'event_at') }} as data_point_key,
  'urgent_care.ae_attendances_12m' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"ecds.attendances","keys":["' || {{ dbt.listagg("replace(replace(lineage_evidence, '[[{\"ref\":\"ecds.attendances\",\"keys\":[\"', ''), '\"]}]]', '')", "'\",\"'", "order by lineage_evidence") }} || '"]}]]'
    as lineage_evidence,
  min(lds_first_seen) as lds_first_seen,
  event_at,
  cast(count(*) as double) as event_amount
from {{ ref('urgent_care_ae_attendances_12m') }}
group by entity_key, event_at
{% endset %}
with rolled as (
  {{ dp_accounting_periods(definition_id='urgent_care.ae_attendances_12m', definition_version=1,
       events_model=none, measure='ae_attendances_12m', window_length=12, window_unit='month',
       tally='sum', tally_unit='attendances', events_sql=rolled_up) }}
),
actual as (select {{ cols }} from rolled),
expected as (
  select {{ cols }} from {{ ref('dp_canonical_accounting') }}
  where data_point_id = 'urgent_care.ae_attendances_12m'
),
a_minus_e as (select {{ cols }} from actual except select {{ cols }} from expected),
e_minus_a as (select {{ cols }} from expected except select {{ cols }} from actual)
select 'unexpected' as problem, * from a_minus_e
union all
select 'missing' as problem, * from e_minus_a
union all
-- the day of two attendances keeps both records in one evidence set
select 'p7 lineage' as problem, entity_key, valid_from, valid_to, tally_value, derivation, lds_first_seen
from rolled
where entity_key = 'p7' and lineage_evidence <> '[[{"ref":"ecds.attendances","keys":["e15","e16"]}]]'
