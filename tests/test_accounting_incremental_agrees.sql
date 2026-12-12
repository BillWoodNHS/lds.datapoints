-- The incremental hook (docs/design/accounting-at-scale.md): urgent_care.ae_attendances_12m v2 reads
-- only rows loaded since its last build and rebuilds the periods of the patients they touch; v1 is
-- built in full. Their periods must be the same. In `make build` both are built in full (from
-- scratch); `make build-incremental` (scripts/check-incremental.sh) builds v2 four times (after a
-- skipped periods build, with late attendances for p6 and p25, windows closing for p2 and p27, and
-- the as-of date moving back) and runs this test after builds 3 and 4.
-- v2 is a draft: built on the dev and pr targets, in neither the UAT nor the production stream.
{{ config(enabled=(target.name in ['dev', 'pr'])) }}
{% set cols = "entity_key, valid_from, valid_to, tally_value, derivation, lineage_evidence, lds_first_seen" %}
with incremental as (select {{ cols }} from {{ ref('urgent_care_ae_attendances_12m_v2__periods') }}),
full_build as (select {{ cols }} from {{ ref('urgent_care_ae_attendances_12m__periods') }})
select 'only incremental' as problem, * from (select * from incremental except select * from full_build) a
union all
select 'only full' as problem, * from (select * from full_build except select * from incremental) b
