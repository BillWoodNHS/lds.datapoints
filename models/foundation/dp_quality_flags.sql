-- Data-quality flags from status resolution (docs/design/status-endings.md, section 3.8): every
-- assertion that a platform rule or a status group's implausible-evidence rule touched, with the
-- action taken (accept, remap or ignore). One row per assertion and rule.
select
  data_point_id,
  definition_version,
  entity_type,
  entity_key,
  source_id,
  ev_date as asserted_date,
  raw_value,
  eff_value as effective_value,
  rule,
  action,
  lineage_evidence,
  lds_first_seen
from {{ ref('dp_status_steps') }}
where rule is not null
