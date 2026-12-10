# Phenotype attributes and per-phenotype views

**Status: proposal, not built.** Dec 10, 2026. Nothing here is in force. It amends a rule marked
settled ("Column contracts are law", rule 2 in `CLAUDE.md`), so it needs the owner's decision
(OQ57). The design choices that are still open are OQ58 to OQ60 in
[open-questions.md](../open-questions.md).

## Why

Feedback from Eddie (WNL ICB): a phenotype presented on its own often needs columns of its own.
Here, every phenotype of a type has exactly the same columns, so it can't have any.

Packing the extra columns into one `VARIANT` (JSON) column would keep the schema fixed, but analysts
would have to unpack the JSON in every query and would get no column types or descriptions. The
aim is:

1. **A minimum schema per phenotype.** Every phenotype still produces its type's contract, so
   anything that reads across phenotypes keeps working.
2. **Typed extra columns,** declared and documented per phenotype.
3. **A simple read.** An analyst reads one phenotype as one object with plain columns, like a WNL
   `fct_person_*` model.

## The current pattern: one object per type

Yes: today every phenotype of a type is collated into one canonical object, and one presented
view, per type and stream. Requirements section 3 states it: "All definitions of one type are
presented in a single table, distinguished by `data_point_id`." A convergence lands in the status
objects. The deployed objects for each stream (`prod`, and `_uat` for the UAT stream) are:

| Schema | Objects | Kind | Read by |
| --- | --- | --- | --- |
| `dp_work` | One table per phenotype version (its SQL model). A status phenotype in assertion mode emits assertions here | table | the engine only |
| `dp_foundation` | Entitlement timeline, quality flags, registry, assurance, subscribers, opt-outs, use filter, value sets. Generated status steps and periods (`<model>__steps`, `<model>__periods`) and convergence models | table | the engine only |
| `dp_canonical` | `dp_canonical_status`, `_measurement`, `_relational`, `_accounting`, `_constellation` (plus `_uat` copies). Each is a `union all` of every phenotype of that type in the stream, contract columns only, plus the registry columns (`definition_provenance`, `definition_owner`, ...) | table | the engine; LDS engineers |
| `dp_presented`, `dp_presented_uat` | `dp_status`, `dp_measurement`, `dp_relational`, `dp_accounting`, `dp_constellation` | secure view | subscribers |

The presented views each serve **every** subscriber: there is not one view per subscriber. The view
works out who is asking when it is queried (`CURRENT_ACCOUNT()` on Snowflake, `var('dp_subscriber')`
on DuckDB). It then applies entitlement, the visibility bound, hidden phenotypes, opt-outs, the use
filter, departure closure and the key remap (`dp_present`, [presentation](../concepts/presentation.md)).
To read one phenotype, an analyst filters a type's view: `where data_point_id = 'qof.diabetes.register'`.

```mermaid
flowchart LR
  subgraph dp_work
    A[qof_diabetes_gp]
    B[clinical_body_weight]
    C[...one table per phenotype version]
  end
  subgraph dp_canonical
    S[(dp_canonical_status)]
    M[(dp_canonical_measurement)]
  end
  subgraph dp_presented
    VS[[dp_status]]
    VM[[dp_measurement]]
  end
  A --> S
  C --> S
  B --> M
  S --> VS
  M --> VM
```

This works well for reading across phenotypes ("every status a patient has on a date"). It is
awkward for reading one phenotype, and it has no room for columns that only one phenotype has.

## What the WNL models show

`wnl-icb-analytics/dbt-analytics` (public) has the models that analysts write today. Its extra
columns fall into three groups, and each needs a different answer:

| Kind | Examples (WNL model: columns) | Answer |
| --- | --- | --- |
| **Another phenotype in disguise** | `fct_person_diabetes_register`: `diabetes_type`, `age`. `int_bmi_all`: `bmi_category`. `int_blood_pressure_latest`: `is_hypertensive_range` | Keep it a phenotype of its own and **show it alongside** (below). Copying its logic into another phenotype's columns repeats the rule, and the two copies can disagree |
| **An evidence summary** | Most registers: `earliest_diagnosis_date`, `latest_diagnosis_date`, `latest_resolved_date`, `all_*_concept_codes`, `all_*_concept_displays` | **Evidence summary columns** worked out by the engine from `lineage_evidence`, the same for every phenotype |
| **Specific to the phenotype** | `int_bmi_all`: `bmi_source`, `requires_lower_bmi_thresholds`. `int_blood_pressure_latest`: `is_home_bp_event`, `is_abpm_bp_event`. `fct_person_ckd_register`: `was_downstaged` | **Declared attributes** |

Only the last group needs new columns per phenotype. Without the other two mechanisms, most
"custom" columns would be copies of logic that exists elsewhere.

Blood pressure also tests the measurement contract itself. Systolic and diastolic are one reading
but two values. Today that is two measurement points sharing a date. A declared attribute
(`paired_with`, the other point's key) or a measurement type that holds a pair (OQ60) would
join them.

## The proposal

### 1. The contract becomes the minimum

Every phenotype still emits its type's contract columns, first and in order. After them it may
emit the columns it declares. The canonical tables are unchanged: they still `union all` the
contract columns only. So everything that reads across phenotypes keeps working: convergence,
constellations, `dp_as_of_date`, the per-type presented views and the PMI.

### 2. Declared attributes

A phenotype lists its extra columns in `meta.dp.attributes`. The model emits them after the
contract, in the declared order:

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

`dpengine validate` and the enforced dbt contract check them, as they check the contract today:

- portable types only (those `contracts.yml` uses);
- no name may clash with a contract or registry column;
- boolean names start `is_` or `has_`;
- each `values` entry is explained, as reference pages require of every fixed value. A dbt test
  checks the column holds only those values;
- no free text and no identifiers of people or staff. A reviewer checks this; `validate` refuses
  names ending `_name`, `_text` or `_notes`;
- the guards are unchanged: the model is still a single select.

The attributes are part of the version: the freeze hash covers them (stage E). Adding, removing or
retyping one needs a new version. The generated phenotype page (`docs/phenotypes/<id>.md`) and
`export-record` list them with their descriptions.

### 3. Evidence summary columns

Every phenotype's view gets the same small set of columns, worked out by the engine from
`lineage_evidence` and the source records it names, so no author writes them. Proposed (OQ60):

| Column | Meaning |
| --- | --- |
| `evidence_count` | Number of source records behind the row |
| `evidence_first_date`, `evidence_last_date` | Earliest and latest clinical date among them |
| `evidence_codes` | The distinct codes, in a stable order |

These replace most of WNL's `earliest_*`, `latest_*` and `all_*_concept_codes` columns. Code
displays come from the value set seeds, which already hold them.

### 4. Shown alongside, not copied

A phenotype may name others to show alongside it in its view:

```yaml
present_with:
  - {id: qof.diabetes.type, version: 1, as: diabetes_type}
```

For a status, the view joins the named phenotype's value for the same patient, on the date the
reader asks about (`dp_as_of_date`, or today). For other types, it joins on the date of the row. The
column is `as`. The pin works as `inputs` does, so the freeze covers it.

The shown-alongside phenotype keeps its own presentation rules. If the subscriber opted out of it,
or the use filter hides it, the column is null.

### 5. One view per phenotype

`dpengine generate` writes one more secure view per visible phenotype, per stream, in the presented
schema, named after the phenotype id (`qof.diabetes.register` becomes `dp_qof_diabetes_register`).
It shows, in this order:

1. the presented columns of its type, as in the per-type view;
2. its declared attributes, joined on `data_point_key` from the phenotype's model;
3. the evidence summary;
4. the shown-alongside columns.

It is built by `dp_present`, so the same steps apply in the same order (entitlement, visibility
bound, hidden, opt-outs, use filter, departure closure, key remap), and it adds no new path to data.
`lineage_evidence` and the canonical `entity_key` stay unpresented, as today.

```mermaid
flowchart LR
  subgraph dp_work
    A[clinical_bmi<br/>contract + attributes]
  end
  subgraph dp_canonical
    M[(dp_canonical_measurement<br/>contract only)]
  end
  subgraph dp_presented
    VM[[dp_measurement<br/>every measurement]]
    VB[[dp_clinical_bmi<br/>one phenotype, all its columns]]
  end
  A -->|contract columns| M
  M --> VM
  M -->|rows of clinical.bmi| VB
  A -->|attributes, on data_point_key| VB
```

What the analyst reads:

```sql
select entity_key, measured_at, std_value, bmi_source, requires_lower_bmi_thresholds,
       evidence_codes
from dp_presented.dp_clinical_bmi
```

## How the deployed objects change

| Schema | Today | Proposed |
| --- | --- | --- |
| `dp_work` | One table per phenotype version, contract columns only | The same tables, with the declared attributes after the contract. A status phenotype in assertion mode carries them through `__steps` and `__periods` (see "Status phenotypes" below) |
| `dp_foundation` | As above | Adds `dp_evidence_summary` (one row per `data_point_key`), built from `lineage_evidence` |
| `dp_canonical` | One table per type and stream, contract columns | **Unchanged** |
| `dp_presented`, `_uat` | Five secure views per stream, one per type | The five per-type views, unchanged, **plus one secure view per visible phenotype per stream**. Hidden components get none, as they are never presented |

The counts are for each stream. There is still no object per subscriber, because each view works
out its subscriber at query time. Today's repository would go from 5 views to about 34 in
production, because all 29 released phenotypes are visible. At London scale it would be several hundred, which is a Snowflake grant and naming question
rather than a cost one: views hold no data. Schema-level future grants cover the new views
without a grant per view.

Two kinds of object stay deliberately per type. The canonical tables stay per type because the
engine (convergence, constellations, presentation, the PMI) reads across phenotypes. The per-type
views stay because a subscriber asking "every status a patient has" should not need to union
hundreds of views.

## Problems this must solve

**Status phenotypes in assertion mode.** The model emits assertions, and the engine turns them
into periods. A period may rest on many assertions, so an attribute needs a rule for which
assertion's value the period takes:

- `start`: the assertion that started the period. It never shows anything later than the start,
  so departure closure can't leak it.
- `latest`: the latest assertion in the period. This is what WNL's `latest_*` columns mean, but a
  subscriber's view closes the period at departure, so the value has to be the latest on or before
  that subscriber's closure date. `dp_present` would work it out from the steps per subscriber.
  That costs more, but the alternative is showing evidence from after the patient left.

The proposal is `start` only to begin with, with `latest` later if analysts need it (OQ58). OQ56
asks the same question about `derivation` and should be decided with it. Phenotypes that emit
periods directly, and every other type, have no such problem: an attribute describes its own row.

**Departure closure and dates.** A status period closed at departure must not show a later date
in any column. The engine knows which attributes are dates (`data_type`). It shows any date or
timestamp attribute later than the subscriber's closure date as null, and caps the evidence
summary at that date. A non-date attribute can't be checked this way, so the authoring guide
requires a status attribute to describe the period's own evidence. Reviewers check it.

**Versions and the view's columns.** A view is named after the id, not the version, and shows the
released version, as the per-type views do. When a new version with different attributes is
released, the view's columns change on that release. That is a breaking change for anyone reading
the view (OQ59). Options:

- name views by version (`dp_clinical_bmi_v2`), so they never change underneath a reader, but
  every reader must move at each release;
- keep the id name and record attribute changes in the CHANGELOG and the catalogue as breaking;
- keep the id name and allow only added attributes within an id; a removed or retyped attribute
  needs a new id.

The proposal is the third: it matches how the contract itself changes.

**Convergence and constellations.** A convergence is generated, so no author writes SQL that
could emit attributes. It gets the evidence summary and `present_with`, but no declared attributes
to begin with. A constellation is an authored select, so it may declare attributes like any other
type.

**The PMI.** Requirements item 13 lets a manifest say which attributes of a point are promoted to
the PMI. Declared attributes would become promotable too. The PMI is not built (`dp_canonical_pmi_current`
is empty), so this only needs noting.

## What it changes in the rules

| Rule or decision | Today | Proposed |
| --- | --- | --- |
| `CLAUDE.md` rule 2, "Column contracts are law" | Every definition produces exactly its type's columns | Every phenotype produces its type's columns, first and in order. It may add declared attributes, which only its own view shows |
| `docs/principles.md`, contracts row | "exactly its type's columns" | "its type's columns, then only the attributes it declares" |
| Requirements section 3 | "All definitions of one type are presented in a single table" | Unchanged, plus one view per phenotype |
| Requirements item 13 (PMI) | Promotes "attributes" of a point | Declared attributes may be promoted |

## Build plan, if adopted

Each step brings its tests first, a worked example with expected results, the reference pages
and a CHANGELOG entry, as the OLAF stages did.

1. **Declared attributes and per-phenotype views** for the types that emit their own rows
   (measurement, relational, accounting, constellation, and status phenotypes that emit periods).
   Worked example: `clinical.body_weight` declares `is_converted_from_imperial` (p4's 176 lb, 79.83
   kg). NEL's `dp_clinical_body_weight` shows it, and departure closure applies to it as to the
   per-type view.
2. **Evidence summaries** in every per-phenotype view. Worked example: the diabetes register's
   first and last evidence dates and codes for p2.
3. **`present_with`.** Worked example: the diabetes register showing a diabetes type phenotype.
   This needs a `qof.diabetes.type` status, which doesn't exist yet.
4. **Attributes on status phenotypes in assertion mode,** once OQ58 is decided.

## Not proposed

- A `VARIANT` attributes column on the canonical tables. It keeps one shape but loses types,
  descriptions and the simple read. It remains an option for a later "all attributes of every
  phenotype" view if one is wanted.
- One view per subscriber. The views already work out their subscriber at query time, and that
  stays.
- Extra columns on the canonical tables. A wide, mostly empty canonical table would make every
  reader across phenotypes pay for columns they don't use.
