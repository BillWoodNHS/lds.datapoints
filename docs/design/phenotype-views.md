# Phenotype attributes, per-phenotype views and latest data points

**Status: adopted (R45 to R52, R58); F1 to F5 built.** Dec 10, 2026. Stage F builds it, one step per pull
request ([build plan](#build-plan-stage-f)). Accounting as periods, which stage F also builds, has
its own page: [accounting-periods.md](accounting-periods.md). Ideas set aside for later are in
[future-opportunities.md](../future-opportunities.md).

## Why

Feedback from Eddie (WNL ICB): a phenotype presented on its own often needs columns of its own.
Here, every phenotype of a type has exactly the same columns, so it can't have any.

The aim is:

1. **A minimum schema per phenotype.** Every phenotype still produces its type's contract, so
   anything that reads across phenotypes keeps working.
2. **Typed extra columns,** declared and documented per phenotype.
3. **A simple read.** An analyst reads one phenotype as one object with plain columns, like a WNL
   `fct_person_*` model, and gets each patient's history over time, not only the current value.
4. **A latest view:** each current patient's latest data point per phenotype, from which the PMI
   is built.

## The current pattern: one object per type

Today every phenotype of a type is collated into one canonical table and one presented view per
type and stream. Requirements section 3 states it: "All definitions of one type are presented in a
single table, distinguished by `data_point_id`." A convergence lands in the status objects. For each
stream (`prod`, and `_uat` for the UAT stream):

| Schema | Objects | Kind | Read by |
| --- | --- | --- | --- |
| `dp_work` | One table per phenotype version (its SQL model). A status phenotype in assertion mode emits assertions here | table | the engine only |
| `dp_foundation` | Entitlement timeline, quality flags, registry, assurance, subscribers, opt-outs, use filter, value sets. Generated status steps and periods (`<model>__steps`, `<model>__periods`) and convergence models | table | the engine only |
| `dp_canonical` | `dp_canonical_status`, `_measurement`, `_relational`, `_accounting`, `_constellation`: each a `union all` of every phenotype of that type, contract columns only, plus the registry columns (`definition_provenance`, `definition_owner`, ...). `dp_canonical_pmi_current` was an empty placeholder until stage F5 | table | the engine; LDS engineers |
| `dp_presented`, `dp_presented_uat` | `dp_status`, `dp_measurement`, `dp_relational`, `dp_accounting`, `dp_constellation` | secure view | subscribers |

Each presented view serves **every** subscriber: there is no object per subscriber. The view works
out who is asking when it is queried (`CURRENT_ACCOUNT()` on Snowflake, `var('dp_subscriber')` on
DuckDB). It then applies entitlement, the visibility bound, hidden phenotypes, opt-outs, the use
filter, departure closure and the key remap (`dp_present`, [presentation](../concepts/presentation.md)).
To read one phenotype, an analyst filters a type's view on `data_point_id`.

This works well for reading across phenotypes. It has no room for columns that only one phenotype
has, and no view of each patient's latest data points.

## What the WNL models show

`wnl-icb-analytics/dbt-analytics` (public; OGL v3 and MIT, Crown copyright) holds the models
analysts write today. Their extra columns fall into three groups:

| Kind | Examples (WNL model: columns) | Answer |
| --- | --- | --- |
| **Another phenotype in disguise** | `fct_person_diabetes_register`: `diabetes_type`, `age`. `int_bmi_all`: `bmi_category`. `int_blood_pressure_latest`: `is_hypertensive_range` | Its own phenotype. Combining phenotypes into one view is a [future opportunity](../future-opportunities.md) |
| **An evidence summary** | Most registers: `earliest_diagnosis_date`, `latest_diagnosis_date`, `latest_resolved_date`, `all_*_concept_codes` | Engine-made evidence summaries, after stage G (OQ60) |
| **Specific to the phenotype** | `int_bmi_all`: `bmi_source`, `requires_lower_bmi_thresholds`. `int_blood_pressure_latest`: `is_home_bp_event`. `fct_person_ckd_register`: `was_downstaged` | **Declared attributes** (this page) |

Many WNL models are also snapshots (`*_by_month`, `*_latest`). Here they become history (periods
and events over time) plus `dp_latest`.

## Every data point is an event over time

Each type presents history, not only the current value:

| Type | Each row is | "On date D" means |
| --- | --- | --- |
| status | a period, `presumed_start` to `presumed_end` (null = open) | the period covering D |
| measurement | one measurement at `measured_at` | the latest measurement on or before D |
| relational | a relationship from `start_date` to `end_date` (null = open) | the relationship covering D |
| accounting | a period over which a rolling count holds ([accounting-periods.md](accounting-periods.md)) | the period covering D; no row means zero |
| constellation | a result from `valid_from` to `valid_to` | the row covering D |

## The design

### 1. The contract becomes the minimum (R45)

Every phenotype still emits its type's contract columns, first and in order. After them it may emit
the attributes it declares, and nothing else. Rule 2 in `CLAUDE.md` becomes: "Every phenotype
produces its type's columns, first and in order, then only the attributes it declares."

### 2. Declared attributes, typed where they are written (R46)

A phenotype lists its attributes in `meta.dp.attributes`, and its SQL emits them as plain typed
columns after the contract:

```yaml
meta:
  dp:
    id: clinical.bmi
    type: measurement
    attributes:
      - name: bmi_source
        data_type: varchar
        description: "Whether the BMI was recorded as a value or calculated from height and weight."
        values:
          recorded: "A BMI observation."
          calculated: "Weight over height squared, from the nearest height."
      - name: requires_lower_bmi_thresholds
        data_type: boolean
        description: "True for ethnic groups for which NICE sets lower BMI thresholds."
```

`dpengine validate` and the enforced dbt contract on the phenotype's model check them:

- portable types only (those `contracts.yml` uses);
- no name may clash with a contract or registry column;
- boolean names start `is_` or `has_`;
- each `values` entry is explained, and a generated test checks the column holds only those;
- no free text and no identifiers of people or staff: `validate` refuses names ending `_name`,
  `_text` or `_notes`, and reviewers check the rest;
- the guards are unchanged: the model is still a single select.

The attributes are part of the version, so the freeze hash covers them (stage E). Within an id,
attributes may only be added: removing or retyping one needs a new id (R48). The phenotype page and
`export-record` list them.

A convergence is generated, so it declares none. A constellation is an authored select and may.

### 3. Stored in one VARIANT column in canonical (R46)

The engine packs the declared attributes into one `attributes` column when it generates the
canonical union: `VARIANT` on Snowflake, `JSON` on DuckDB, null for a phenotype with none. The
canonical tables keep one shape per type, and a new phenotype never changes their columns.

Attributes travel inside the row, so presentation applies to them as it does to the rest of the
row: there is no second path to data. A `dp_attr()` macro reads an attribute with its declared type
on either platform (rule 9).

**Performance.** The canonical tables are written sorted by `data_point_id`, then `entity_key`.
Snowflake then keeps each micro-partition to few phenotypes. That gives two benefits:

- a per-phenotype read skips the other phenotypes' partitions;
- the VARIANT's keys are consistent within a partition, so Snowflake stores them as typed
  sub-columns instead of parsing JSON.

With full recompute, sorting on insert gives this without automatic clustering. A null VARIANT
costs almost nothing. Both points are to be confirmed on Snowflake by a check script, assumed to
hold until then.

### 4. Attributes on status periods (R47)

A status phenotype in assertion mode emits assertions, and the engine builds periods from them.
Each attribute says which assertion its value comes from. Every status attribute declares `take`,
in either mode:

| `take` | Value from | Shown to a subscriber whose view closes the period at departure |
| --- | --- | --- |
| `start` | the assertion that started the period | as is |
| `end` | the assertion that ended the period. Null if the engine ended it (expiry, death, `ended_by`) or it is open | null |

An analyst can also join to the next period for its starting assertion's attributes. `end` covers
a period with no next period, such as a resolution with nothing after it. A status phenotype that
emits periods directly writes each attribute's value itself, but still declares `take`: an `end`
attribute describes how the period ended, so it is shown as null in a period closed by departure,
whoever built the period.

Any date or timestamp attribute later than the subscriber's closure date is shown as null. A
status attribute must describe the period's own evidence; reviewers check this, because the engine
can only check dates.

The resolved period's `derivation` follows the same rule: it is that of the assertion that started
the period (R52, resolving OQ56).

**As built (stage F3).** `take` is required on every status attribute: there is no default, so an
author decides. `dp_status_periods` joins the assertions back to the steps that applied them,
without changing the state machine: the opening step's assertion gives `start` attributes and
`derivation`; the closing step's assertion (progression, regression, contested) or the best-ranked
terminal assertion on the end date gives `end` attributes. A pooled convergence's periods stay
`converged` (OQ62). `dp_present` applies the closure rules from the generated
`dp_status_attribute_rules()`: in the per-type view it rebuilds the packed `attributes` of an
affected row, in a phenotype's view each typed column. Worked examples: `renal.ckd_register.gp` v2
(start and end attributes, a departure, an inferred start) and `renal.ckd_stage.gp` v2 (an `end`
attribute through progression, regression, resolution and death).

A third option, `latest` (the latest confirming assertion, taken on or before each subscriber's
closure date), is a [future opportunity](../future-opportunities.md).

### 5. Per-phenotype views (R48)

`dpengine generate` writes a secure view for each phenotype that declares attributes, and for any
other phenotype that sets `present.own_view: true`. Hidden phenotypes get none.

- **Where:** in the `dp_phenotypes` schema (`dp_phenotypes_uat` for the UAT stream), so the
  per-type schema stays short and one schema-level grant covers them.
- **Name:** the phenotype id with dots as underscores, without a version (`dp_clinical_bmi`, and
  `dp_clinical_bmi_uat` in the UAT schema, as the per-type views are named).
- **Which version (R58):** each stream decides by the version it builds. The production view shows
  the released version and exists only if that version declares attributes or sets `own_view`; the
  UAT view shows the latest UAT or released version, only that one. So a UAT version with a new
  attribute gets a UAT view first, and the production view appears, or gains the column, at
  release. Because attributes are only ever added within an id, a release never removes a column.
- **Columns:** the presented columns of its type, then each declared attribute as a typed column.
- **How:** through `dp_present`, with the phenotype filter inside the view's own definition.
  Snowflake disables some optimisations in secure views, so a view stacked on `dp_status` with an
  outer `where data_point_id = ...` might scan the whole status table. A check script confirms the
  pushdown (`scripts/snowflake-checks/phenotype_view_pushdown.sql`, OQ61); it is assumed to hold
  until then.

```mermaid
flowchart LR
  subgraph dp_work
    A[clinical_bmi<br/>contract + typed attributes]
  end
  subgraph dp_canonical
    M[(dp_canonical_measurement<br/>contract + attributes VARIANT)]
  end
  subgraph dp_presented
    VM[[dp_measurement<br/>every measurement]]
  end
  subgraph dp_phenotypes
    VB[[dp_clinical_bmi<br/>one phenotype, typed columns]]
  end
  A -->|engine packs attributes| M
  M -->|dp_present| VM
  M -->|dp_present, this phenotype only, unpacked| VB
```

What the analyst reads:

```sql
select entity_key, measured_at, std_value, bmi_source, requires_lower_bmi_thresholds
from dp_phenotypes.dp_clinical_bmi
```

The per-type views keep their columns and gain `attributes` (the VARIANT), for anyone reading
across phenotypes.

### 6. Latest data points: `dp_latest` (R49, R50)

A presented secure view with one row per **current patient** per phenotype: the latest data point,
with its attributes. It is an SCD1-style view over the history views.

**Current patient:** in the subscriber's sphere at the build's as-of date (`dp_as_of_date`), and
not deceased by then. `dp_latest` uses the same clock as the history it is built from, not the date
of the query. A patient who has left
drops out, so the canonical "latest" row is exactly what the subscriber would see, and there is no
work per subscriber. A subscriber that needs a departed patient's last value reads the history
views. Excluding deceased patients is a deliberate choice to revisit
([future opportunities](../future-opportunities.md)).

**Latest, by type (R50):**

| Type | Latest row |
| --- | --- |
| status | The latest period, open or ended, so a resolved register entry shows with its end date |
| measurement | The latest `measured_at` (then `recorded_at`, then `data_point_key`) |
| accounting | The period covering the as-of date; none if there isn't one (a count of zero) |
| relational | The latest of each `relationship_type` |
| constellation | The latest row |

**How:** a canonical table, `dp_canonical_latest`, rebuilt each run, holds the latest row per
patient and phenotype. `dp_latest` presents it through `dp_present`, restricted to current patients.
No departure closure applies, because no current patient has departed. It holds the contract's
common columns, a short `value` summary per type, and `attributes`. Per-phenotype latest views
are not proposed. A phenotype's own view filtered to the latest row gives the same answer.

**As built (F5):** `dp_canonical_current_patients` lists each commissioner's current patients (in
the entitlement timeline on the as-of date, without a `demographics.deceased` start on or before it).
`dp_canonical_latest` and `_uat` hold the latest rows of every patient, in one shape for every type
([columns](../reference/columns.md#-latest-dp_latest-and-dp_canonical_latest), OQ69); `dp_latest` and
`dp_latest_uat` (`macros/dp_latest.sql`) keep the subscriber's current patients, visible phenotypes
it has not opted out of, and the use filter, and remap the key. Worked example: p2 is in SEL's
`dp_latest` with its CKD register period ended on 2022-06-01, and absent from NEL's; p26, still
registered with a NEL practice, died on 2025-05-10 and is in no one's (`tests/test_latest_presented.sql`,
`tests/test_current_patients.sql`).

Erroneously future-dated evidence would make "latest" wrong here first. Guarding against it is a
platform-wide [future opportunity](../future-opportunities.md).

### 7. The PMI is built from `dp_latest` (R51)

The PMI is one row per current patient, with a column for each promoted phenotype (`pmi.promote`),
and the attributes each phenotype's `pmi` setting names. It is built only from
`dp_canonical_latest`, and presented per subscriber like `dp_latest`.

A PMI column shows the current state only (requirements, PMI). So a status column shows the
latest period only while it is open, and is null once it has ended; `dp_latest` still shows the
ended period with its end date. Other types show their latest row as `dp_latest` does.

**As built (F5):** `pmi.columns` names columns of the latest shape (`value`, `value_number`,
`valid_from`, ...) or declared attributes. A relational phenotype is promoted only with one target per
source on any date (`relationship.cardinality`, R59), and shows it while it holds. Each stream promotes
the version it builds. `dp_canonical_pmi_current` and `_uat` hold one row per patient with a promoted
value; `dp_pmi` and `dp_pmi_uat` one row per current patient, with a phenotype's columns null where
the subscriber opted out of it or may not see it under the use filter. Worked example: the diabetes
and CKD registers, `qof.diabetes.gp`, body weight, A&E attendances (0 where no period holds, R61) and
the registered practice (`many_to_one`) are promoted. The CKD register
is null for p2 and p3 (ended); `qof.diabetes.gp` is null for every SEL patient (opted out)
(`tests/test_pmi_presented.sql`, `tests/test_optout_hides_only_its_phenotype.sql`).

This closes known gap 6 (the PMI is not presented). Gap 20 stays open: the PMI still takes one
column per phenotype, not per status group. Who approves a promotion is still OQ7.

## How the deployed objects change

| Schema | Today | After stage F |
| --- | --- | --- |
| `dp_work` | One table per phenotype version | The same, with declared attributes after the contract. Accounting phenotypes emit events ([accounting-periods.md](accounting-periods.md)) |
| `dp_foundation` | Engine tables, status steps and periods | Status steps and periods carry `attributes`. Adds accounting periods (`<model>__periods`) |
| `dp_canonical` | One table per type, contract columns; empty PMI placeholder | One table per type, contract columns plus `attributes`, sorted by `data_point_id`. Adds `dp_canonical_latest`. The PMI table is built from it |
| `dp_presented`, `_uat` | Five secure views, one per type | The five, each with `attributes`; plus `dp_latest` and `dp_pmi` |
| `dp_phenotypes`, `_uat` | none | One secure view per phenotype that declares attributes or opts in |

There is still no object per subscriber. Views hold no data; one schema-level future grant per
schema covers new views.

## What it changes in the rules

| Rule or decision | Today | After stage F |
| --- | --- | --- |
| `CLAUDE.md` rule 2, "Column contracts are law" | Every definition produces exactly its type's columns | Every phenotype produces its type's columns, first and in order, then only the attributes it declares (R45) |
| `docs/principles.md`, contracts row | "exactly its type's columns" | As rule 2 |
| Requirements section 3 | All definitions of one type in a single table | Unchanged, plus per-phenotype views and `dp_latest` |
| Requirements, PMI | Current-only wide table, attributes promoted | Built only from `dp_latest`, current patients only (R49, R51) |
| Requirements section 15, accounting window anchor | Open | Rolling windows, as periods (R53, [accounting-periods.md](accounting-periods.md)) |

## Build plan: stage F

Each step is its own pull request. Each brings its tests first, a worked example with expected
results, the reference and concept pages, and a CHANGELOG entry, and passes `make ci` and
`make scope`.

| Step | What | Worked example | Breaking? |
| --- | --- | --- | --- |
| **F1** (built) | `meta.dp.attributes`; validation; generated value tests; `attributes` packed in canonical; `dp_attr()`; canonical tables sorted by `data_point_id` | `clinical.body_weight` declares `is_converted_from_imperial` (p4's 176 lb) | Adds a canonical column |
| **F2** (built) | `dp_phenotypes` views, through `dp_present`; `present.own_view`; Snowflake check script for filter pushdown and VARIANT sub-columns | NEL's `dp_clinical_body_weight`, departure closure included | No |
| **F3** | Status attributes through steps and periods, `take: start \| end`; closure rules; `derivation` from the starting assertion (R52) | A status phenotype with a start and an end attribute, and a patient who departs | Resolved `derivation` may change |
| **F4** | Accounting as periods ([accounting-periods.md](accounting-periods.md)) | `urgent_care.ae_attendances_12m` | **Yes**: accounting contract and authoring |
| **F5** (built) | `dp_canonical_latest`, `dp_latest`, the PMI from it | p2: in SEL's `dp_latest`, absent from NEL's (departed); p26: in no one's (dead) | The PMI's shape (empty before), and `pmi.columns` |

## After stage F: stage G (its own branch)

Stage G starts on its own branch, from the end of stage F or once stage F is merged:

- an assessment of WNL's models: which become phenotypes here, and of which type (**G1, done:**
  [wnl-assessment.md](wnl-assessment.md), which also proposes the order of what follows);
- source definitions for OLIDS and the commissioning datasets (SUS APC, SUS OP, ECDS) (**G2,
  decided:** they come from a conformed layer, its own project; [conformed-layer.md](conformed-layer.md),
  R79 and R80).

WNL's OLIDS tables are LDS's own outputs, read from a database WNL calls `DATA_LAKE`, so their
object and column names are ours. The commissioning datasets there are the tables LDS emits too
(R71; the assessment, section 5). If WNL models over an intermediate layer of its own, that is a second
pass.
