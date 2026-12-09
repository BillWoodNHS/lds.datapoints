-- R39: subscribers in one key set receive the same keys; a subscriber in another set receives
-- different ones. Every subscriber shares the set `london` to begin with.
with subs as (select distinct subscriber_id, key_set from {{ ref('dp_subscribers') }}),
pairs as (
  select a.subscriber_id as a_id, b.subscriber_id as b_id,
         a.key_set = b.key_set as same_set,
         {{ dp_remap_key("'p1'", 'a.key_set') }} = {{ dp_remap_key("'p1'", 'b.key_set') }} as same_key
  from subs a cross join subs b
)
select a_id, b_id, 'keys do not follow the key set' as problem from pairs where same_set <> same_key
union all
select 'london', 'own_set', 'a separate key set gives the same key'
where {{ dp_remap_key("'p1'", "'london'") }} = {{ dp_remap_key("'p1'", "'own_set'") }}
