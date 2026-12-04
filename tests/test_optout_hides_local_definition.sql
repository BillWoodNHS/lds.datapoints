-- A subscriber that has opted out of a local definition must not see it. Skipped when no opt-out exists for the subscriber.
select p.*
from {{ ref('dp_constellation') }} p
where p.data_point_id in (
  select data_point_id from {{ ref('dp_subscription_optouts') }} where subscriber_id = '{{ var("dp_subscriber") }}'
)
