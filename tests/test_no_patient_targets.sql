-- A relational target that is a patient would reach subscribers as its core pseudonym: dp_present
-- remaps entity_key per key set, not target_entity_key (known gap 25). Until it does, no relational
-- phenotype may point at a patient, in either stream.
select 'prod' as stream, data_point_id, data_point_key
from {{ ref('dp_canonical_relational') }}
where target_entity_type = 'patient'
union all
select 'uat' as stream, data_point_id, data_point_key
from {{ ref('dp_canonical_relational_uat') }}
where target_entity_type = 'patient'
