-- No opt-out may name a phenotype LDS owns for every subscriber.
select o.subscriber_id, o.data_point_id
from {{ ref('dp_subscription_optouts') }} o
join {{ ref('dp_registry') }} r on r.data_point_id = o.data_point_id
where r.owner = 'lds'
