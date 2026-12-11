-- Snowflake check for stages F2 and F3 (docs/design/phenotype-views.md, OQ61): per-phenotype views
-- and status attributes at departure.
--
-- Three questions, answered on synthetic data that the script makes itself. It needs no tables, no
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
--     filter still prunes micro-partitions. Snowflake may also hide a secure view's scan details, so
--     the script does not rely on them: the same filter through a PLAIN view is the baseline, and
--     bytes and partitions scanned come from this session's query history (result cache off).
--     Expected: the secure view with the filter inside (B) scans about as much as the plain view
--     (A), a small fraction of the table (about 1 partition in 50); an outer filter on a secure
--     view of the whole table (C) may scan more.
-- Q3. Rebuilding a status row's attributes at departure (stage F3, macros/dp_present.sql and
--     dp_pack_values in macros/dp_attributes.sql). The per-type view writes
--     case when ... then object_construct_keep_null(<values read with get()>) else attributes end:
--     an OBJECT in one branch, the VARIANT column in the other; an `end` attribute and a date later
--     than the departure become null.
--     Expected: two rows. Departed: 'start_value', null, null, and the null keys kept (true).
--     Not departed: 'start_value', 'end_value', 2023-09-15, true.
--   All three hold: close OQ61.
--   Q1 or Q3 differs: change the Snowflake branch of macros/dp_attributes.sql.
--   B scans about as much as C, and far more than A: the filter does not prune inside a secure
--                view; raise it with the platform team (clustering, or plain views over a secure
--                base).
--   If the pruning numbers are hidden (null) for B and C: compare bytes_scanned; if that is hidden
--                too, compare total_elapsed_time with A, and ask the platform team to read the same
--                three queries in SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY, which keeps those columns
--                for the account. Do not close OQ61 on elapsed time alone.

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

-- A: the baseline, a plain (not secure) view with the filter inside
create temporary view plain_view as
select entity_key, cast(get(attributes, 'is_flag') as boolean) as is_flag
from canonical_check
where data_point_id = 'phenotype_07' and definition_version = 1;

-- B: what dp_present writes, a secure view with the filter inside
create secure temporary view phenotype_view as
select entity_key, cast(get(attributes, 'is_flag') as boolean) as is_flag
from canonical_check
where data_point_id = 'phenotype_07' and definition_version = 1;

-- C: for comparison, a secure view of the whole table, filtered from outside
create secure temporary view type_view as
select data_point_id, entity_key, attributes
from canonical_check;

alter session set use_cached_result = false;

select count(*), count_if(is_flag) from plain_view;                         -- A
select count(*), count_if(is_flag) from phenotype_view;                     -- B
select count(*) from type_view where data_point_id = 'phenotype_07';        -- C

-- what each scanned (the three queries above, newest first)
select query_text, bytes_scanned, partitions_scanned, partitions_total, total_elapsed_time
from table(information_schema.query_history_by_session(result_limit => 20))
where query_text ilike 'select count(*)%from %_view%'
order by start_time desc
limit 3;

-- Q3: rebuilding attributes at departure (the shape dp_present writes for the per-type view)
with canonical as (
    select
        column1 as is_departed,
        object_construct_keep_null(
            'stage', 'start_value', 'resolution', 'end_value', 'recorded_on', '2023-09-15'::date
        )::variant as attributes
    from values (true), (false)
),

presented as (
    select
        is_departed,
        case
            when is_departed then object_construct_keep_null(
                'stage', cast(get(attributes, 'stage') as varchar),
                'resolution', case when true then null else cast(get(attributes, 'resolution') as varchar) end,
                'recorded_on', case
                    when cast(get(attributes, 'recorded_on') as date) > '2023-06-30'::date then null
                    else cast(get(attributes, 'recorded_on') as date)
                end
            )
            else attributes
        end as attributes
    from canonical
)

select
    is_departed,
    cast(get(attributes, 'stage') as varchar) as stage,
    cast(get(attributes, 'resolution') as varchar) as resolution,
    cast(get(attributes, 'recorded_on') as date) as recorded_on,
    array_contains('resolution'::variant, object_keys(attributes)) as is_null_key_kept
from presented
order by is_departed desc;
