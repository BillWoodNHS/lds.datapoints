-- Snowflake check for stage F2 (docs/design/phenotype-views.md, OQ61): per-phenotype views.
--
-- Two questions, answered on synthetic data that the script makes itself. It needs no tables, no
-- grants beyond creating TEMPORARY objects in the current schema, and no patient data. Every object
-- it creates is temporary and disappears when the session ends. Run it in a worksheet, statement by
-- statement, on a scratch schema in a non-production account.
--
-- Q1. Packing and reading attributes (macros/dp_attributes.sql). object_construct_keep_null keeps a
--     null attribute as a key, as DuckDB's json_object does; get() and cast() read each portable
--     type back.
--     Expected: one row: true, 2024-01-15, 2024-01-15 10:30:00.000, 63.96, 'converted', true, true
--     (the last two: the null attribute is a key, and reads back as null).
--
-- Q2. Filter pushdown through a secure view (macros/dp_present.sql). A per-phenotype view filters on
--     data_point_id INSIDE its own definition, over a canonical table written sorted by
--     data_point_id. Snowflake disables some optimisations in secure views; this checks that the
--     filter still prunes micro-partitions.
--     Expected: in the operator statistics of the query on phenotype_view, the TableScan's
--     partitions scanned is a small fraction of partitions total (about 1 in 50 here). Compare with
--     the second query, an outer filter on a secure view of the whole table: if that one scans every
--     partition, keep the filter inside each view, as dp_present does.
--   Both hold:   close OQ61.
--   Q1 differs:  change the Snowflake branch of macros/dp_attributes.sql.
--   Q2 scans everything even with the filter inside: raise it with the platform team (clustering,
--                or non-secure views over a secure base).

-- Q1: packing and reading
with packed as (
    select
        object_construct_keep_null(
            'is_converted', true,
            'on_date', '2024-01-15'::date,
            'at_time', '2024-01-15 10:30:00'::timestamp,
            'kg', 63.9565,
            'how', 'converted',
            'is_missing', null
        ) as attributes
)

select
    cast(get(attributes, 'is_converted') as boolean) as is_converted,
    cast(get(attributes, 'on_date') as date) as on_date,
    cast(get(attributes, 'at_time') as timestamp) as at_time,
    round(cast(get(attributes, 'kg') as double), 2) as kg,
    cast(get(attributes, 'how') as varchar) as how,
    array_contains('is_missing'::variant, object_keys(attributes)) as is_missing_kept,
    cast(get(attributes, 'is_missing') as boolean) is null as is_missing_null
from packed;

-- Q2: a canonical-like table of 50 phenotypes, 200,000 rows each, written sorted by data_point_id
create temporary table canonical_check as
select
    'phenotype_' || lpad(mod(seq4(), 50)::varchar, 2, '0') as data_point_id,
    1 as definition_version,
    uuid_string() as entity_key,
    object_construct_keep_null('is_flag', mod(seq4(), 2) = 0) as attributes,
    randstr(200, random()) as padding
from table(generator(rowcount => 10000000))
order by data_point_id;

create temporary secure view phenotype_view as
select entity_key, cast(get(attributes, 'is_flag') as boolean) as is_flag
from canonical_check
where data_point_id = 'phenotype_07' and definition_version = 1;

create temporary secure view type_view as
select data_point_id, entity_key, attributes
from canonical_check;

-- the filter inside the view (what dp_present does)
select count(*), count_if(is_flag) from phenotype_view;

select operator_type, operator_statistics:pruning:partitions_scanned::int as scanned,
       operator_statistics:pruning:partitions_total::int as total
from table(get_query_operator_stats(last_query_id()))
where operator_type = 'TableScan';

-- for comparison: an outer filter on a secure view of the whole table
select count(*) from type_view where data_point_id = 'phenotype_07';

select operator_type, operator_statistics:pruning:partitions_scanned::int as scanned,
       operator_statistics:pruning:partitions_total::int as total
from table(get_query_operator_stats(last_query_id()))
where operator_type = 'TableScan';
