# Accounting at scale

**Status: built (three changes, Dec 2026).** Follows [accounting-periods.md](accounting-periods.md)
(stage F4). Decided by the owner after the F4 review: the daily roll-up as the documented pattern,
warehouse size classes, and an optional incremental hook. Open points are OQ66 and OQ67.

## The problem

An accounting definition emits one row per event, and the engine builds the periods over which the
count in the window holds. At London scale (every GP appointment, every prescription) three costs
grow: the events stored again in `dp_work`, the compute of rebuilding every patient's periods every
night, and the warehouse that work runs on.

Periods already compress well when events are regular: a patient seen every 7 days, counted over 7
days, has one period for the whole run, because each appointment leaves the window as the next
arrives. They are no smaller than the events when events are far apart (one period each) and up to
twice as many when they are close but irregular. The smallest form that still answers "how many on
any date" is the list of change points, which is the periods themselves; so the savings below are in
what is stored besides them, and in how often it is recomputed.

## 1. Roll up to one row per patient per day (authoring pattern)

For a high-volume source, a definition emits one row per patient per day: `tally: sum`, the day's
count in `event_amount`, `dp_lineage_json()` holding the day's records as one evidence set. Dated
events can change the answer only at midnight, so the periods are the same; the events table shrinks
by the number of records per patient-day. No engine change. Not for windows in minutes or hours.
Checked by `tests/test_accounting_daily_rollup.sql`; [authoring guide](../authoring-guide.md#high-volume-sources-roll-up-to-one-row-per-patient-per-day).

## 2. Warehouse size classes

`meta.dp.compute`: `xs`, `s`, `m`, `l`, `xl` or `2xl`. The platform maps each class to a warehouse per
environment (`DP_WAREHOUSE_<CLASS>`), so a definition never names one, and a pre-hook on the
definitions and generated folders switches to it for that model (`macros/dp_compute.sql`). The models
the engine generates from a definition (status steps and periods, accounting events and periods, a
convergence) carry its class. The class is how a model is run, not what it computes: it is outside
the approval hash and may change on a frozen version. Without one, the build's default warehouse.

Considered and not chosen: ephemeral or view materialisation of the events. Compute, not storage, is
the cost at scale; an ephemeral model loses its contract and column tests and may be computed more
than once; a view only moves a full rebuild elsewhere.

## 3. The incremental hook (optional, per definition)

A definition declares `accounting.incremental: true` and adds one line:

```sql
where loaded_at > {{ dp_since() }}
```

`dp_since()` is the latest `lds_first_seen` the engine already holds for it: the definition reads only
rows loaded after the last build, and on the first build or a full refresh reads everything. The
engine generates:

| Model | Materialisation | Holds |
| --- | --- | --- |
| `<model>` (the definition) | table | the events loaded since the last build |
| `<model>__events` | incremental, one row per `data_point_key` | every event |
| `<model>__periods` | incremental, delete and insert per patient | the periods, plus `dp_as_of_end` (not in the contract) |

On an incremental build the periods are rebuilt, from all their events, for the patients whose
periods can have changed, and only them:

1. patients with rows in the definition's model: new, late (an old date, loaded now) or reloaded;
2. patients with an event arriving or leaving its window between the as-of instant of the last build
   (`dp_as_of_end`) and this one's, in either direction.

Any other patient's periods are exactly as they were. Validation: the flag and the hook go together,
and only on accounting definitions.

**Assumptions**, recorded in OQ67: a source row keeps its `loaded_at`; rows loaded at the same
instant as the last load read were read with it; a row deleted or changed in place in the source
leaves the store only on a full refresh, run on a schedule; a full refresh rebuilds the definition
and its generated models together (`dbt build --full-refresh -s <model>+`), never the store alone.

**Worked example:** `urgent_care.ae_attendances_12m` v2 (draft), the same as v1 with the hook.
`make build-incremental` (`scripts/check-incremental.sh`) builds it as of 2025-06-01 with only the rows
loaded by then, then incrementally as of the project's as-of date with every row (later loads; p5's
attendance of 2025-12-20, loaded 2026-11-01; p27's window ending between the two dates). Its periods
must equal v1's, built in full (`tests/test_accounting_incremental_agrees.sql`), and its own model
must hold only the rows loaded after the first build.

## Not done

- Computing periods by a running total of arrivals and departures, in place of the range join (a
  cheaper single pass; sums of fractional amounts would need a decimal type to cancel exactly).
- Lineage by rule (a period's evidence as "the rows definition X version N emits for this patient
  between these dates") in place of listing every event: a change to the lineage format (rule 5).
