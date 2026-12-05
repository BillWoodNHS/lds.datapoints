-- Status resolution takes one recursive step per event per entity. Snowflake stops a recursive CTE
-- at MAX_RECURSIONS (100 by default), so fail here first, on any target: raise the account limit or
-- thin the evidence before that happens (docs/known-gaps.md).
select data_point_id, entity_type, entity_key, max(seq) as events
from {{ ref('dp_status_steps') }}
group by data_point_id, entity_type, entity_key
having max(seq) > {{ var('dp_max_status_events', 90) }}
