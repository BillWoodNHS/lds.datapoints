# Presentation: what each subscriber sees

**In plain English.** The canonical tables hold one copy of every data point for London. No
subscriber reads them. Each subscriber (an ICB, or a provider receiving an ICB's data) reads
**presented views** that show only the patients it has a relationship with, only what happened up
to the day that relationship ended, without the phenotypes it chose not to receive, and with
patient keys of its own key set.

**Technically.** The presented views (`dp_status`, `dp_measurement`, `dp_relational`,
`dp_accounting`, `dp_constellation`, and `_uat` for the UAT stream) are secure views made by the
`dp_present` macro (`macros/dp_present.sql`). On Snowflake the calling subscriber is found from
`CURRENT_ACCOUNT()` matched against `accounts` in `governance/subscribers.yml`; on DuckDB from
`var('dp_subscriber')`. `lineage_evidence` and the canonical `entity_key` are not presented.
`attributes` (a phenotype's declared extra columns, packed into one column; stage F1) is presented as
it is, on the rows the steps below keep.

## 🔁 The steps, in order

```mermaid
flowchart TD
  C[(dp_canonical_type)] --> E[1. Entitlement: keep patients related to<br/>the subscriber's commissioner]
  E --> B[2. Visibility bound: keep points that start<br/>before the relationship's last end]
  B --> H[3. Drop hidden phenotypes]
  H --> O[4. Drop phenotypes the subscriber opted out of]
  O --> U[5. Use filter, when switched on]
  U --> D[6. Status only: departure closure]
  D --> K[7. Replace the key with the key set's key]
  K --> V[[Presented view]]
```

| Step | Setting | What it does |
| --- | --- | --- |
| Entitlement | `subscribers.commissioner_id`; `dp_entitlement_timeline` | A patient is in a commissioner's sphere while registered with one of its practices or resident in one of its LSOAs (PDS histories, merged into periods). |
| Visibility bound | `visibility_bound` in `contracts.yml` | A point is visible if its date (`presumed_start`, `measured_at`, `start_date`, `window_end` or `valid_from`, by type) is on or before the end of the patient's last period in the sphere. Open if the patient is still there. The whole history before that is visible. |
| Hidden | `visibility: hidden` | Building-block components are in canonical but never presented. |
| Opt-out | `governance/subscriptions/<subscriber>.yml` `exclude` | Removes only that phenotype's rows (R40). Phenotypes built from it are unchanged. |
| Use filter | `platform.yml` `filter_presented_by_use`, `subscribers.uses` | When on, a subscriber that lists uses sees only phenotype versions approved for one of them, at the level the use needs, by an authority whose scope covers it. Off today; `dp_use_filter` is built so its effect can be reviewed. |
| Departure closure | none: always applied | A status period still open, or ending later than the patient's departure, ends on the departure date with `end_reason` `departure_of_entity` and `departure_closed` true. |
| Key set | `subscribers.key_set` | Subscribers in one key set receive the same pseudonymised keys (R39); one moved to its own set receives its own. |

> [!IMPORTANT]
> Departure closure is why canonical data never contains `departure_of_entity` (rule 7 in
> `CLAUDE.md`): the same patient leaves different subscribers on different dates.

## 🧪 Worked example: the diabetes register for NEL

Entitlement in the seeds:

| Patient | NEL sphere | SEL sphere |
| --- | --- | --- |
| p2 | 2015-01-01 to 2022-12-31 | from 2023-01-01 |
| p3 | 2012-01-01 to 2023-06-30 | from 2023-07-01 |
| p7 | none | from 2014 |

```mermaid
gantt
  title p2: canonical register and NEL's view
  dateFormat YYYY-MM-DD
  axisFormat %Y
  section Entitlement
  NEL sphere              :2015-01-01, 2022-12-31
  SEL sphere              :2023-01-01, 2025-12-31
  section qof.diabetes.register
  Canonical (open)        :2019-01-15, 2025-12-31
  NEL view (closed)       :crit, 2019-01-15, 2022-12-31
  SEL view (open)         :2019-01-15, 2025-12-31
```

What NEL's `dp_status` shows for `qof.diabetes.register` (expected results:
`seeds/expected/expected_nel_register_presented.csv`, checked by `tests/test_departure_closure_nel.sql`):

| Patient | Canonical | NEL sees | Why |
| --- | --- | --- | --- |
| p2 | from 2019-01-15, open | 2019-01-15 to 2022-12-31, `departure_of_entity` | p2 left NEL on 2022-12-31. |
| p3 | from 2022-09-09, open | 2022-09-09 to 2023-06-30, `departure_of_entity` | p3 left NEL on 2023-06-30. |
| p7 | from 2021-05-01, open | nothing | p7 was never in NEL's sphere. |

## 🧪 Worked example: opt-outs (SEL)

`governance/subscriptions/sel.yml` excludes `nel.segmentation.diabetes_frequent_ae` (another ICB's
local phenotype) and `qof.diabetes.gp` (a shared component). SEL sees no rows of either. It still
sees `qof.diabetes.register`, which is built from `qof.diabetes.gp`: an opt-out hides a phenotype's
own rows, not what is built from it. GSTT receives SEL's cut (`commissioner_id: SEL`) but has its own
subscription file, so SEL's opt-outs do not apply to it.

> [!CAUTION]
> A subscription file speaks only for its own subscriber: `subscriber:` must match the file name,
> which is what CODEOWNERS protects. `validate` fails a file that names another subscriber.

## 🧪 Worked example: the use filter (NEL, if it were switched on)

> [!NOTE]
> The use filter is **off** today (`filter_presented_by_use.enabled: false`). `dp_use_filter` is built
> anyway, so its effect can be reviewed before it is switched on (OQ50).

NEL lists `uses: [planning_and_analysis]`, which needs level 3. Today only the London CDG's
level 3 approvals qualify, so with the filter on NEL would see only `qof.diabetes.css`,
`qof.diabetes.gp`, `qof.diabetes.register` and `qof.diabetes.sus`. Subscribers that list no uses are
not filtered.

## 🔑 Key sets

> [!WARNING]
> All subscribers are in the key set `london` today, so p2 has the same key in every view. The key in
> the seeds is a placeholder (`md5` of the key, the key set and a salt), not a pseudonymisation fit for
> production, which uses the LDS mapping table (`dp_remap_key`, [placeholders.md](../placeholders.md)).
