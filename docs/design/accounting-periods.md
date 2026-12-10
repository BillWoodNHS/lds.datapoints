# Accounting as periods

**Status: adopted (R53 to R55), not yet built.** Dec 10, 2026. Stage F, step F4
([phenotype-views.md](phenotype-views.md#build-plan-stage-f)).

## The problem

An accounting phenotype answers "how many X has this patient had in the past window?", for
example A&E attendances in the past 12 months. Today it is a snapshot: the model counts at one date,
`dp_as_of_date`, and each build gives one row per patient (`window_start`, `window_end`,
`tally_value`). There is no history. Keeping history that way would mean a new row per patient
every day, which is the cost we want to avoid.

## The reframe

The question "how many A&E attendances has this patient had in the past 7 days?" has the same
answer on many consecutive days. An accounting row records **the period over which the answer is
exactly N**:

> Patient X had N attendances in the past 12 months on every date from A to B. Then M on every
> date from B+1 to C.

Every data point is then an event over time ([phenotype-views.md](phenotype-views.md#every-data-point-is-an-event-over-time)):
for any date D, the row covering D gives the answer, and no row means zero (R54).

### 🧪 Example: twice a day, a 7-day window

A patient attends exactly twice a day, every day, from 1 March to 31 May. With a 7-day window:

| From | To | Attendances in the past 7 days |
| --- | --- | --- |
| 1 Mar | 1 Mar | 2 |
| 2 Mar | 2 Mar | 4 |
| ... | ... | ... |
| 6 Mar | 6 Mar | 12 |
| 7 Mar | 31 May | **14** |
| 1 Jun | 1 Jun | 12 |
| ... | ... | ... |
| 6 Jun | 6 Jun | 2 |
| from 7 Jun | | no row: zero |

Three months of attendances give one long row and twelve short ones, not ninety-odd daily rows.

## How the engine builds the periods

The count changes only on two kinds of date:

- an **event date** e: the count goes up;
- the **day an event leaves the window**: e plus the window length. The count goes down.

The window is defined forwards from each event: an event on date e counts on every date from e up
to the day before e plus the window. The answer on date D is the number (or sum) of events counting
on D. Defining it from the event, not by subtracting the window from D, makes the change points and
the definition agree by construction. With a window in months they would not otherwise: date
arithmetic clamps at month ends, so 31 Jan plus one month is 28 Feb, while 28 Feb minus one month is
28 Jan. For a window in days this is the same as today's snapshot count ("after D minus the window,
up to and including D"); for months it differs only at month ends.

For each patient the engine:

1. takes every event date and every leave date as a change point;
2. counts (or sums) the events in the window at each change point;
3. merges neighbouring change points with the same answer into one period;
4. drops periods whose answer is zero.

A patient has at most about two rows per event, however long the history, and no work is done per
day. When new events arrive, only the periods after the earliest new event change, which suits
incremental builds later.

Periods are built up to `dp_as_of_date`. The period covering that date is open (`valid_to` null),
as a status period is: a later event may change it.

## What the author writes (R55)

The author emits **events**, not counts: one row per thing to count, with its date and lineage. The
phenotype declares the window and what to count:

```yaml
meta:
  dp:
    id: urgent_care.ae_attendances_12m
    type: accounting
    accounting:
      measure: ae_attendances_12m
      window: {length: 12, unit: month}   # unit: day | month
      tally: count                        # count | sum (of event_amount)
      tally_unit: attendances
```

The event columns are the envelope (key, entity, derivation, lineage, `lds_first_seen`) plus
`event_date` and, for `tally: sum`, `event_amount`. The engine writes the periods.

## The new accounting contract

| Column | Meaning |
| --- | --- |
| `measure` | What is tallied |
| `window_length`, `window_unit` | The rolling window (for example 12, `month`) |
| `valid_from`, `valid_to` | The period over which the answer holds; `valid_to` null while it still holds at the as-of date |
| `tally_value`, `tally_unit` | The answer: a count or a sum, never zero |

`window_start` and `window_end` go. A period's lineage is every event counted at any date in it.

**Presentation:** the visibility bound is `valid_from`. Departure closure applies as for status: a
period open at, or ending after, the subscriber's departure date ends on that date.

## Accounting facts that are statuses in disguise

"Has had 7 or more A&E attendances in the past 7 days" is a state, not a count. It is a status
phenotype whose evidence is the accounting periods with `tally_value` of 7 or more, merged where
they touch. Write it as a status. Engine support for thresholds over an accounting phenotype is a
[future opportunity](../future-opportunities.md).

## What breaks

- The accounting contract (above) and the authoring pattern: models emit events.
- `urgent_care.ae_attendances_12m` is rewritten, with new expected results.
- Constellations that read accounting rows (`nel.segmentation.diabetes_frequent_ae`) read the
  period covering their date instead of the single snapshot row.
