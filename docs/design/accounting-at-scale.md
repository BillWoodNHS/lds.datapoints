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
by the number of records per patient-day. No engine change. Not for windows in minutes or hours, and
not with the incremental hook (section 3).
Checked by `tests/test_accounting_daily_rollup.sql`; [authoring guide](../authoring-guide.md#high-volume-sources-roll-up-to-one-row-per-patient-per-day).

## 2. Warehouse size classes

`meta.dp.compute`: `xs`, `s`, `m`, `l`, `xl` or `2xl`. The platform maps each class to a warehouse per
environment (`DP_WAREHOUSE_<CLASS>`; no switch where it is unset, and none on the `pr` target, which
builds untrusted SQL), so a definition never names one, and a pre-hook on the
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
where loaded_at >= {{ dp_since() }}
```

`dp_since()` is the latest `lds_first_seen` the engine already holds for it: the definition reads
the rows loaded at or after the last load it read (those at that instant again, so a load committed
in two parts at one instant is not missed; the store's key drops the duplicates). On the first build
or a full refresh it reads everything. The engine generates:

| Model | Materialisation | Holds |
| --- | --- | --- |
| `<model>` (the definition) | table | the events loaded since the last build |
| `<model>__events` | incremental, one row per `data_point_key` | every event |
| `<model>__periods_build` | incremental, delete and insert per patient | the periods, one marker row per rebuilt patient, and per row the as-of instant and store watermark it was built with |
| `<model>__periods` | view | the periods: the build table less its markers, contract columns only |

On an incremental build the periods are rebuilt, from all their events, for the patients whose
periods can have changed, and only them:

1. patients with rows in the definition's model: new, late (an old date, loaded now) or re-read;
2. patients with rows in the store loaded at or after the store's newest row when the periods were
   last built (inclusive, like the hook): rows a build stored while its periods build failed or was
   not selected;
3. patients with an event arriving or leaving its window between the as-of instant their own periods
   were last built for and this build's, in either direction; and patients with no row yet;
4. patients with periods but no events left in the store: their source rows were deleted and the
   definition and store refreshed in full while the periods were built incrementally.

Each rebuilt patient also gets a marker row, so delete and insert clears its old periods even when it
now has none (the as-of date moved back before all its events). Any other patient's periods are
exactly as they were.

**Rules the engine enforces:** the flag and the hook go together, only on accounting definitions;
the hook is a `>=` comparison on a column the definition also gives as `lds_first_seen`
(`cast(loaded_at as timestamp) as lds_first_seen`); an incremental definition emits one row per
source record, without `group by`, `select distinct`, `qualify`, `having`, a window (`over (`) or
`dp_lineage_json()`, because a roll-up read incrementally holds only the new records and would
replace the stored one (comments and string literals are ignored when looking for these); no
definition may `ref()` the engine's own models (`__steps`, `__events`, `__periods_build`); the
event store refuses a full refresh that does not also rebuild its definition, since its only input
is the last load. `make build` and `make build-sel` run with `--full-refresh`, so local builds never
carry incremental state.

**Rule 4's one exception:** `dp_since()` reads the definition's own event store, written by the
engine, without `ref()` (a `ref()` would make the store an input of the definition that feeds it).

**Assumptions**, recorded in OQ67: a source row keeps its `loaded_at`, and no row is loaded with an
earlier `loaded_at` than rows already read; a row deleted from the source leaves the store only on a
full refresh, run on a schedule.

**Worked example:** `urgent_care.ae_attendances_12m` v2 (draft), the same as v1 with the hook.
`make build-incremental` (`scripts/check-incremental.sh`) builds it five times and compares it with v1
built in full: as of 2025-06-01 with only the rows loaded by then; with every row, the store only (a
skipped periods build); the periods as of the project's as-of date (late attendances for p6 and p25,
windows closing for p2 and p27 with no new rows); and as of 2025-06-01 again (p1, p5 and p7 lose every
period); then with p2's attendances deleted from the source, the definition and store refreshed in
full and the periods built incrementally (p2 loses every period). Switching off any one of the four
rules, or the markers, fails it.

## Not done

- Computing periods by a running total of arrivals and departures, in place of the range join (a
  cheaper single pass; sums of fractional amounts would need a decimal type to cancel exactly).
- Lineage by rule (a period's evidence as "the rows definition X version N emits for this patient
  between these dates") in place of listing every event: a change to the lineage format (rule 5).
