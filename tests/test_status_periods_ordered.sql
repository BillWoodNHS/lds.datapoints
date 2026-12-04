-- A status period must not end before it starts.
select data_point_id, entity_key, presumed_start, presumed_end
from {{ ref('dp_canonical_status_uat') }}
where presumed_end is not null and presumed_end < presumed_start
