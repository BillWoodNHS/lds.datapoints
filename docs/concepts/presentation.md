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
| Entitlement | `subscribers.commissioner_id`; `dp_entitlement_timeline` | A patient is in a commissioner's sphere while registered with one of its practices or resident in its area (PDS histories, merged into periods). Practices map to ICBs with the current mapping; residence takes the commissioner PDS derives from the postcode (R83). |
| Visibility bound | `visibility_bound` in `contracts.yml` | A point is visible if its date (`presumed_start`, `measured_at`, `start_date`, or the date of `valid_from`, by type) is on or before the end of the patient's last period in the sphere. Open if the patient is still there. The whole history before that is visible. |
| Hidden | `visibility: hidden` | Building-block components are in canonical but never presented. |
| Opt-out | `governance/subscriptions/<subscriber>.yml` `exclude` | Removes only that phenotype's rows (R40). Phenotypes built from it are unchanged. |
| Use filter | `platform.yml` `filter_presented_by_use`, `subscribers.uses` | When on, a subscriber that lists uses sees only phenotype versions approved for one of them, at the level the use needs, by an authority whose scope covers it. Off today; `dp_use_filter` is built so its effect can be reviewed. |
| Departure closure | none: always applied | A status period still open, or ending later than the patient's departure, ends on the departure date with `end_reason` `departure_of_entity` and `departure_closed` true. Its `end` attributes are null (stage F3, R47; `tests/test_phenotype_view_ckd_register.sql`). In any period, closed by the departure or not, a date or timestamp attribute later than the departure is null (`tests/test_phenotype_view_ckd_stage.sql`). |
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

## 🪟 A view per phenotype

**In plain English.** A phenotype with columns of its own (attributes) also gets a view of its own,
holding only that phenotype, with each attribute as an ordinary column. The same steps above apply:
a subscriber sees the same patients and dates in it as in the per-type view.

**Technically.** `dpengine generate` writes `models/phenotypes/<stream>/dp_<id>.sql` (with `_uat` in
the UAT stream) for each visible phenotype whose version in that stream declares attributes or sets
`present.own_view: true` (R48, R58). Each is a secure view in `dp_phenotypes` (`dp_phenotypes_uat`)
calling `dp_present` with the phenotype: the filter on `data_point_id` and `definition_version` is
inside the view, and each attribute is unpacked with `dp_attr()` into a typed column, after the
registry columns, in declared order, in place of the packed `attributes`.

| | Production (`dp_phenotypes`) | UAT (`dp_phenotypes_uat`) |
| --- | --- | --- |
| Which version | the released version | the latest UAT or released version, only that one |
| When it exists | that version declares attributes or sets `own_view` | the same, for its version |
| Name | `dp_clinical_body_weight` | `dp_clinical_body_weight_uat` |

Within an id attributes are only added, in order (R48), and `validate` refuses a change that would
remove a released id's production view, so a release adds a view or its columns and never removes
or retypes one. Retiring the id removes its view.

### 🧪 Worked example: NEL and SEL's view of body weight

`clinical.body_weight` v1 is released with no attributes; v2 (UAT) declares
`is_converted_from_imperial`. So there is `dp_phenotypes_uat.dp_clinical_body_weight_uat` and, until
v2 is released, no production view. p3 was weighed in NEL in 2022 (64 kg) and in SEL in 2024
(141 lb); p3 left NEL on 2023-06-30. Expected results: `seeds/expected/expected_body_weight_view.csv`,
checked by `tests/test_phenotype_view_body_weight.sql` for each subscriber.

| Patient | Measured | Weight | `is_converted_from_imperial` | NEL sees | SEL sees |
| --- | --- | --- | --- | --- | --- |
| p1 | 2025-02-02 | 85 kg | false | yes | no |
| p3 | 2022-03-01 | 64 kg | false | yes | yes |
| p3 | 2024-01-15 | 141 lb (63.96 kg) | true | no: after p3 left NEL | yes |
| p4 | 2025-06-06 | 176 lb (79.83 kg) | true | yes | no |
| p5 | 2025-08-08 | 70 kg | false | yes | no |

```sql
select entity_key, measured_at, std_value, is_converted_from_imperial
from dp_phenotypes_uat.dp_clinical_body_weight_uat
```

> [!NOTE]
> On Snowflake, that the filter inside a secure view still prunes the canonical table's
> micro-partitions, and that VARIANT reading behaves as on DuckDB, is assumed until
> `scripts/snowflake-checks/phenotype_view_pushdown.sql` runs (OQ61).

## 🕐 Latest data points and the PMI

**In plain English.** Two more views answer "what is true of my patients now?". `dp_latest` gives
each current patient's latest value of every phenotype: one row per patient and phenotype (for a
relational phenotype, one per relationship type). `dp_pmi`
gives one row per current patient, with a column for each phenotype promoted to it. A current patient
is one in the subscriber's area on the build's as-of date, and alive. A patient who has left, or has
died, is not in either view; their history stays in the per-type views.

**Technically** (stage F5, R49 to R51). `dp_canonical_current_patients` (and `_uat`) lists each
commissioner's current patients: in the entitlement timeline on `dp_as_of_date`, without a start of
the death point (`demographics.deceased`, `governance/platform.yml`, the version built in the stream)
on or before it; an undated death counts. `dp_pmi` works out which promoted phenotypes the subscriber
may see in a CTE (Snowflake allows subqueries only in WHERE clauses). `dp_canonical_latest` holds every
patient's latest row per phenotype version, by type (R50), in one shape
([columns](../reference/columns.md#-latest-dp_latest-and-dp_canonical_latest)).
`dp_canonical_pmi_current` is built only from it, with the columns each version's
[`pmi`](../reference/definition.md#pmi) names; a status column only while its period is open. The
secure views `dp_latest` and `dp_pmi` (`_uat` in the UAT stream; `macros/dp_latest.sql`) keep the
subscriber's current patients and remap the key. `dp_latest` drops hidden phenotypes and those the
subscriber opted out of or may not see under the use filter; `dp_pmi` shows those phenotypes'
columns as null. In `dp_pmi` an accounting count is 0, not null, for a current patient with no period
holding: no period means zero. No visibility bound or departure closure applies: no current patient has departed.

### 🧪 Worked example: p2 and p26

p2 left NEL for SEL on 2023-01-01; p26 is still registered with a NEL practice but died on
2025-05-10. Expected results: `seeds/expected/expected_latest_presented.csv`,
`expected_pmi_presented.csv` and `expected_current_patients.csv`, checked for each subscriber by
`tests/test_latest_presented.sql`, `tests/test_pmi_presented.sql` and `tests/test_current_patients.sql`.

| | NEL | SEL |
| --- | --- | --- |
| Current patients | p1, p4, p5, p6 (not p26: dead) | p2, p3, p7 |
| p2 in `dp_latest` | absent (departed) | present, including `renal.ckd_register`: its latest period, ended on 2022-06-01 |
| p2 in `dp_pmi` | absent | `qof_diabetes_register__value` `register` from 2019-01-15; `renal_ckd_register__value` null (ended); `urgent_care_ae_attendances_12m__value_number` 0 (no period holds) |
| `qof_diabetes_gp__value` | shown (p1, p6) | null for every patient (SEL opts out of `qof.diabetes.gp`) |

```sql
select entity_key, qof_diabetes_register__value, renal_ckd_register__value,
       urgent_care_ae_attendances_12m__value_number
from dp_presented.dp_pmi
```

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
