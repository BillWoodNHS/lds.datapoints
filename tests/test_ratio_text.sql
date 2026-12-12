-- R60: a measurement's ratio as recorded, in dp_latest's `value` (dp_ratio_text): whole numbers without
-- a decimal point, the same on DuckDB and Snowflake; null unless both parts are present.
with cases (numerator, denominator, expected) as (
  select cast(6 as double), cast(9 as double), '6/9'              -- Snellen visual acuity
  union all select cast(1 as double), cast(64 as double), '1/64' -- a titre, 1:64
  union all select cast(2.5 as double), cast(10 as double), '2.5/10'
  union all select cast(null as double), cast(9 as double), cast(null as varchar)
  union all select cast(6 as double), cast(null as double), cast(null as varchar)
)
select numerator, denominator, expected, {{ dp_ratio_text('numerator', 'denominator') }} as actual
from cases
where coalesce({{ dp_ratio_text('numerator', 'denominator') }}, '~') <> coalesce(expected, '~')
