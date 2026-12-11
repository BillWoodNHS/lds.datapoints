-- The incremental hook (docs/design/accounting-at-scale.md): urgent_care.ae_attendances_12m v2 reads
-- only rows loaded since its last build and rebuilds the periods of the patients they touch; v1 is
-- built in full. Their periods must be the same. In `make build` both are built in full (a fresh
-- database); `make build-incremental` (scripts/check-incremental.sh) builds v2 twice, the second time
-- incrementally with later loads, a late attendance (p5) and a later as-of date (p27's window ends in
-- between), then runs this test.
{% set cols = "entity_key, valid_from, valid_to, tally_value, derivation, lineage_evidence, lds_first_seen" %}
with incremental as (select {{ cols }} from {{ ref('urgent_care_ae_attendances_12m_v2__periods') }}),
full_build as (select {{ cols }} from {{ ref('urgent_care_ae_attendances_12m__periods') }})
select 'only incremental' as problem, * from (select * from incremental except select * from full_build) a
union all
select 'only full' as problem, * from (select * from full_build except select * from incremental) b
