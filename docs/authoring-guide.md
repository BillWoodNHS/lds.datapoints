# Authoring guide

You are writing a **phenotype**: the rule that produces data points, each the value for one person
on one date. Its definition is a dbt model plus a `meta.dp` block. Terms follow OLAF, the OneLondon
Shared Analytics Framework ([olaf-crosswalk.md](olaf-crosswalk.md),
[design/olaf-alignment.md](design/olaf-alignment.md)).

## 🚀 Your first phenotype, step by step

1. **Choose the type** (table below) and copy the closest worked example.
2. **Scaffold it:** `dpengine new-definition --type status --owner nel --id nel.<domain>.<name>`.
   It writes a draft model and YAML under `models/definitions/<owner>/<domain>/`.
3. **Write the select** in the type's column contract ([columns](reference/columns.md)). Read sources
   with `source()`, code lists with `dp_value_set()`, other data points with `ref()`.
4. **Fill `meta.dp`** ([definition reference](reference/definition.md)): pins for every value set and
   input, `name` and `purpose`.
5. **Run** `make generate`, then `make ci`. Fix what it reports; `sqlfluff fix <file>` fixes most
   style findings.
6. **Open a pull request** with your files and a `CHANGELOG.md` entry, and nothing of another
   owner's (`make scope`). It stays `lifecycle: draft` until you move it to `uat`, then `released`.

## 🧩 Choose a type

| Type | Answers | Copy | Contract |
| --- | --- | --- | --- |
| `status` | What was true, from when to when? (smoking status, CKD stage, homeless) | `lifestyle.smoking.gp` (assertions), `renal.ckd_stage.gp` (ordered) | [status columns](reference/columns.md#-status-type-status-and-status-convergences) |
| `measurement` | A value measured at a time (body weight, HbA1c) | `clinical.body_weight` | [measurement](reference/columns.md#-measurement) |
| `relational` | A relationship from when to when (registered with a practice); declare its [cardinality](reference/definition.md#relationship): can a patient have more than one target on a date? | `pds.registered_practice` (`many_to_one`) | [relational](reference/columns.md#-relational) |
| `accounting` | A count or sum over a rolling window, as periods; the SQL emits events (A&E attendances in the past 12 months) | `urgent_care.ae_attendances_12m` | [accounting](reference/columns.md#-accounting) |
| `constellation` | A result from several different data points (diabetes and frequent A&E) | `nel.segmentation.diabetes_frequent_ae`, `gstt.diabetes.weight_recorded` | [constellation](reference/columns.md#-constellation) |
| `convergence` | One status across sources (the diabetes register) | `qof.diabetes.register` (`any_of`), `renal.ckd_register` (`pooled`) | the status contract; the engine writes the SQL ([convergence](concepts/convergence.md)) |

## ➕ Columns of your own: attributes

Every phenotype produces its type's columns first. If your phenotype needs columns of its own (how
a BMI was obtained, whether a weight was converted from pounds), declare them in `meta.dp.attributes`,
select them after the contract columns, and list them under `columns:` after the contract ones
([reference](reference/definition.md#attributes)):

```sql
  cast(null as varchar) as measuring_organisation,      -- the last contract column
  result_unit = 'lb' as is_converted_from_imperial      -- then your attributes, in declared order
```

The canonical table packs them into its `attributes` column; analysts read them with
`dp_attr(attributes, 'is_converted_from_imperial', 'boolean')`, and in your phenotype's own view
(`dp_phenotypes.dp_<id>`) as ordinary columns. Worked example: `clinical.body_weight` v2,
checked by `tests/test_attributes_round_trip.sql` and `tests/test_phenotype_view_body_weight.sql`.
A phenotype without attributes can have its own view too: set `present.own_view: true`
([reference](reference/definition.md#present)).

> [!TIP]
> Before adding an attribute, ask whether it is really another phenotype (a diabetes type, an age, a
> BMI category) or a summary of the evidence (the first and last diagnosis dates). Those belong in
> their own phenotype, or will come from the engine ([future opportunities](future-opportunities.md)).
> Attributes are for facts that only make sense on this phenotype's rows.

A status phenotype's attribute also declares `take`: `start` takes it from the assertion that
started the period, `end` from the assertion that ended it (the next value's, or a terminal value's;
null when the engine ended the period or it is open). A subscriber sees `end` attributes as null
in a period its departure closed, and any date or timestamp attribute later than the patient's
departure as null in every period, so describe the period's own evidence only
([reference](reference/definition.md#attributes)). One record gives one assertion per date and
value: a generated test (`tests/generated/test_<model>__one_assertion_per_record.sql`) fails two
that differ in derivation or attributes, say a code listed in two value sets mapped to one value. Within an id you may only add
attributes: a new version keeps every earlier attribute with the same type and order, and adds new
ones at the end.

## 🔬 Anatomy of a phenotype definition

Folder: `models/definitions/<owner>/<domain>/<id_with_underscores>/` (`lds/` for phenotypes shared
by every subscriber, `<icb>/` for an ICB's). Folders follow the owner, not the provenance. Model
name = id with dots as underscores (`_vN` for a version above 1). The example is
`lifestyle.smoking.gp`, a status in assertion mode.

```yaml
models:
  - name: lifestyle_smoking_gp
    config:
      contract: {enforced: true}
      meta:
        dp:
          id: lifestyle.smoking.gp
          type: status
          provenance: london        # OLAF: level of the body responsible for the definition (national | london | local)
          owner: lds                # the organisation that maintains this implementation
          name: "Smoking status (GP records)"
          purpose: "Smoking status as GP records (OLIDS) record it, as a component of Smoking status."
          version: 1
          lifecycle: released       # draft | uat | released | retired
          role: component           # component | standalone
          visibility: visible       # hidden is allowed for components only
          sources: [olids.observation]
          terminology:              # value sets the SQL reads, each at a pinned version
            - {value_set: lifestyle.smoking_current, version: "1"}
            - {value_set: lifestyle.smoking_ex, version: "1"}
            - {value_set: lifestyle.smoking_never, version: "1"}
          status:
            group: lifestyle.smoking   # the status group: values and rules
            group_version: 1
            mode: assertions           # one row per record; the engine builds the periods
```

And the heart of its SQL: one row per coded record, with the value it asserts.

```sql
select
  {{ dp_key("'lifestyle.smoking.gp'", 'id') }} as data_point_key,
  'lifestyle.smoking.gp' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  '[[{"ref":"olids.observation","keys":["' || id || '"]}]]' as lineage_evidence,
  loaded_at as lds_first_seen,               -- from load metadata, never build time
  'lifestyle.smoking' as status_group,
  status_value,                              -- current_smoker, ex_smoker or never_smoked
  d as clinically_first_dated,
  rec_date as recorded_date,
  d as presumed_start,                       -- the record's date
  cast(null as date) as presumed_end,        -- null: the engine ends periods
  cast(null as varchar) as end_reason,
  false as has_quality_flags
from coded
```

Every setting, and every value it can take, is in the [definition reference](reference/definition.md).
National specifications add `definition_authority` and `citations` ([minimum record](#-minimum-record)).

Rules the engine enforces: the column contract for the type (names, order, types), then only the
attributes you declare (below), model naming,
owner, group and path conventions, one released version per id, valid component and input
references, inputs built where the phenotype is built (lifecycle), the provenance its definition
authority implies (`governance/platform.yml` `definition_levels`), and the minimum record for its
assurance level (below).

## ⛔ What CI rejects
A definition is a single select that reads sources with `source()` and data points with `ref()`.
`dpengine validate` rejects hooks, `config()`, macros, `run_query`, `env_var`, `var()` other than
`dp_as_of_date`, DDL and DML, direct table reads, comma joins, YAML keys beyond the definition
shape, and files other than `.sql`, `.yml`, `.md` and `fixtures/*.csv`. The full list, and why, is
in `docs/checks.md`. SQL style is checked by sqlfluff (`sqlfluff fix <file>` fixes most of it).

## 💡 Rules of thumb
- Contributing datasets: `source()`. OLIDS arrives conformed ([conformed layer](design/conformed-layer.md)): `snomed_code` is already SNOMED, `clinical_effective_date` already corrected (R64), `patient_id` is the patient key; do not repeat those rules.
- Other data points: `ref()`, listed in `meta.dp.inputs` for constellations.
- Populate `lineage_evidence` for every row. Outer array = alternative evidence sets; inner array = items that together evidence the point. `dp_lineage_json()` builds the aggregated form.
- `lds_first_seen` comes from source load metadata, never from build time.
- Status `end_reason` must never be `departure_of_entity`; that is applied at presentation, per subscriber.
- Status points: write assertions (below), not periods, unless the status really needs hand-written periods.

## 🔁 Status points: evidence, not periods
A status definition in `mode: assertions` emits **one row per evidencing record**: `presumed_start`
the clinical date, `status_value` one of its group's values (or a terminal value such as
`resolved`), `presumed_end` and `end_reason` null, `has_quality_flags` false, and the record in
`lineage_evidence`. The engine builds the periods and applies every ending
([status resolution](concepts/status-resolution.md)). Copy `lifestyle.smoking.gp` or `renal.ckd_stage.gp`.

```yaml
status:
  group: renal.ckd_stage               # a group in status_groups/: values, order, terminal values, rules
  group_version: 1                     # the version of the group this version follows
  mode: assertions
  ended_by:                            # optional: other status points whose start ends this one
    - {id: renal.ckd_resolved, version: 1, reason: terminating_clinical_event}
  end_precedence: [entity_terminated, terminating_clinical_event, progression, regression, expiry]
  expiry: {days: 365, from: last_evidence}   # or from: start; null for none
```

- **Status groups** (`status_groups/<owner>/<id>/v<N>.yml`, one file per version) hold
  the values, whether they are `ordered` (a change up is progression, down regression; otherwise
  contested), `terminal_values` that end the open period, `terminal: true` for a status that never
  ends, and the implausible-evidence rules: `transitions` (`remap`, `ignore`, `accept`), `unlisted`,
  `max_regression`. Use an LDS-owned group, or your own ICB's, and pin its version. A group version
  pinned by a released or approved phenotype never changes: a new rule is a new group version
  (`version: N+1` in `v<N+1>.yml`), followed by a new version of each phenotype that should use it. `docs/status-groups.md` (generated)
  draws every group as a state machine; `dpengine validate` rejects a second rule for the same
  transition and a remap to a value the group would ignore, and warns about a value nothing can
  follow.
- **Who may end whom:** an LDS-owned point lists only LDS-owned points in `ended_by`; a partner
  organisation's point lists LDS-owned points or its own organisation's. Death (`governance/platform.yml`) ends every resolved
  status without being listed.
- **What you get:** periods in the canonical table under your definition's id, `has_quality_flags`
  on each, and every rule that fired in `dp_quality_flags`.

## 🧮 Accounting points: events, not windows

Since stage F4 (R53 to R56) an accounting definition does not count anything itself. It emits one
row per thing to count, an **event**: the envelope, then `event_at` (a timestamp; for a date, midnight
at its start) and `event_amount` (for `tally: sum`; null for `count`). Its `meta.dp.accounting` says
how to count them:

```yaml
accounting:
  measure: ae_attendances_12m
  window: {length: 12, unit: month}   # minute, hour, day, week, month or year
  tally: count                        # or sum, of event_amount
  tally_unit: attendances
```

The engine builds the periods over which the answer is the same into `<model>__periods`, and that is
what lands in `dp_canonical_accounting`. A constellation that reads the count refs `<model>__periods`
and pins the accounting phenotype in `inputs` as usual; "the answer now" is the period with
`valid_to` null. The worked example is `urgent_care.ae_attendances_12m`
(`seeds/expected/expected_ae_attendances_periods.csv`).

### High-volume sources: roll up to one row per patient per day

For a source with many events per patient (GP appointments, prescriptions, observations), emit one
row per patient per day rather than one per record, with `tally: sum` and the day's count in
`event_amount`. The periods are the same: dated events can change the answer only at midnight, so
nothing is lost, and the events table is a fraction of the size.

```sql
select
  {{ dp_key("'primary_care.gp_appointments_7d'", 'patient_id', 'cast(appointment_date as date)') }} as data_point_key,
  'primary_care.gp_appointments_7d' as data_point_id,
  1 as definition_version,
  'patient' as entity_type,
  patient_id as entity_key,
  'observed' as derivation,
  cast(null as double) as confidence,
  {{ dp_lineage_json('olids.appointment', 'id') }} as lineage_evidence,  -- the day's records, together
  min(cast(loaded_at as timestamp)) as lds_first_seen,
  cast(cast(appointment_date as date) as timestamp) as event_at,
  cast(count(*) as double) as event_amount
from {{ source('olids', 'appointment') }}
group by patient_id, cast(appointment_date as date)
```

with `accounting: {measure: gp_appointments_7d, window: {length: 7, unit: day}, tally: sum,
tally_unit: appointments}`. Roll up by day only when the window is in days or longer; for a window in
minutes or hours, keep the time. `tests/test_accounting_daily_rollup.sql` checks that the roll-up gives
the worked example's periods. (`olids.appointment` here is illustrative, not a declared source.)

### Very large sources: read only what is new

Add `incremental: true` to the `accounting` block and filter on the source's load column:
`where loaded_at >= {{ dp_since() }}`. Each build then reads only the rows loaded since the last
one (those at the last load's instant again, which the engine drops as duplicates), and the engine
rebuilds only the patients they touch. Use it when a full rebuild is too slow. Emit one row per
source record: an incremental definition may not use `group by`, `select distinct`, `qualify`,
`having` or a window, so it never rolls up; a roll-up read incrementally would hold only the new
records and replace the stored one. Give the load column as `lds_first_seen`
(`cast(loaded_at as timestamp) as lds_first_seen`), so the engine's watermark is the column you filter on. The worked example is
`urgent_care.ae_attendances_12m` v2; the rules and assumptions are in
[accounting at scale](design/accounting-at-scale.md). To give a definition more compute, set
[`compute`](reference/definition.md#compute) (`xs` to `2xl`): the smallest class that builds in time. Reference:
[settings](reference/definition.md#-accounting-settings-type-accounting),
[columns](reference/columns.md#-accounting).

## 📋 Value sets
Read code lists with `{{ dp_value_set('<id>') }}` as a relation, never a table name:

```sql
inner join {{ dp_value_set('qof.diabetes_dx') }} as vs on cast(o.snomed_code as varchar) = vs.code
```

Pin each one in `meta.dp.terminology` (`{value_set: <id>, version: "<v>"}`); the validator checks
that the pins and the SQL agree. Moving a pin is a one-line YAML change, reviewed like any other.

Value sets live in `seeds/value_sets/` (see its README): `lds/<domain>/` or `<org>/<domain>/`, a
CSV of `value_set_version,code` (codes only) and a YAML with the metadata, including the OLAF
`provenance` and, when someone other than the owner is responsible for the list, its
`definition_authority` (for example `nhs_england` for the QOF clusters), checked as for phenotypes.
The owner must be an organisation. LDS-owned phenotypes use LDS-owned value sets only; a partner
organisation's use LDS-owned ones or their own. A version pinned by a released phenotype never changes: add a new version.

## 🔀 Convergence
Declare per-source components (`role: component`), then a convergence definition:
- `rule: pooled` (any source can start, change or end the status): components in `mode: assertions`
  in one group version, listed in **rank order** (on a same-day conflict the higher source wins), each
  pinned to a version, `{id: ..., version: N}`, with `can_reopen: false` if its evidence may not reopen
  a status another source ended. Set
  `group:` and, if needed, `ended_by`, `end_precedence`, `expiry` and `start_from: highest_rank`
  (terminal groups: the start date comes from the best-ranked source, as for the date of death).
- `rule: any_of | all_of | min_n` (plus `n`): periods per source, then their union or overlap. For
  groups with one value only; the validator rejects them for groups with several.

The engine generates its SQL into `models/generated/convergence/`; you do not write it. Components stay visible unless you set `visibility: hidden`.

## 🚦 Lifecycle
`draft` builds only on your machine and in PR checks: it is in no canonical union. `uat` builds in
the UAT stream. `released` builds to production (and UAT). `retired` is not built, so nothing still
built may read it: move readers first. A phenotype reads only inputs built where it is built
(`draft` reads draft, uat or released; `uat` reads uat or released; `released` reads released).
See `docs/governance-setup.md` for who approves what.

## 🧊 Changing an approved phenotype

A version is **frozen** once it is released or has any approval (R41): its SQL (comments and spacing
aside), its settings, the value set versions, status group version and input versions it pins
cannot change. `dpengine scope --base` fails a pull request that changes one, and says which part
changed. Descriptive fields (`description`, `name`, `purpose`, contacts, citations, ...) and
`lifecycle` may still change.

To change the logic, make a new version:

```bash
dpengine new-version --id lifestyle.smoking.gp
```

It copies the latest version to a draft `<model>_vN+1` and lists the phenotypes that read the old
one. Edit the copy, move it through UAT, get it approved, release it, then retire the old version once
nothing built reads it. Readers keep the old version until their owners make new versions pinning
yours: a constellation's pin is the model it `ref()`s, a convergence's is `version:` on each
component. Worked example: `lifestyle_smoking_gp_v2` (draft), pinning status group
`lifestyle.smoking` v2.

A real error in a frozen version (a wrong code, a data protection problem) can be fixed in place by an
amendment in `governance/amendments.yml`: LDS decides it with every authority that approved the
version (R42), and it is merged, in its own pull request, before the fix. The failing
`scope --base` message gives the new hash to record.

## 🏅 Assurance

Lifecycle says where a version is built; assurance says how far it can be trusted, and for what
(OLAF levels 1 to 4, docs/design/olaf-alignment.md section 5). You do not set it in your definition.
An approving authority (`governance/authorities.yml`) records its decision in its own folder,
`governance/assurance/<authority>/<phenotype id>.yml`, in a pull request of its own. A technical
user may enter it for them:

```bash
dpengine approve --authority nel_peer_review --id nel.segmentation.diabetes_frequent_ae \
  --level 2 --use exploratory --decided-on 2026-12-01 --decision-ref "<minute>" --recorded-by <you>
```

- Level 2 is peer review by your own organisation's peer review authority (`nel_peer_review` for
  NEL's phenotypes, `lds_peer_review` for LDS's); level 3 is your ICB's clinical definitions group
  (for your ICB) or the London CDG (across London). Levels 1 and 2 are for exploratory use only.
  See [assurance](concepts/assurance.md).
- The record holds a hash of what it approved: the SQL, settings and pins. An approved version is
  frozen, so the hash keeps matching; if it does not (a record made before the version changed on a
  branch, or an amendment since), `validate` warns and the approval still counts until the
  authority reviews and re-records it. Changing lifecycle or the description keeps it.
- A constellation or convergence is no higher than its weakest input for the same use and scope:
  get the inputs approved first.

> [!CAUTION]
> Link the evidence pack; never put it, or any counts, in this repository: it is public.

## 📝 Minimum record

Every definition carries a record a reader can trust without opening the SQL (OLAF 1 section 9;
docs/design/olaf-alignment.md section 7). What it must hold grows with its assurance level, as
`governance/platform.yml` `minimum_record` sets:

- **Always:** `name` (short, human) and `purpose` (what it identifies, and why).
- **Level 2:** `intended_users`, `coverage` (which patients and records it can see), `contact_role`
  (a team or role, never a person's email: this repository is public).
- **Level 3 and 4:** `limitations`, `effective_from` and `review_by` (dates, `'YYYY-MM-DD'`). A
  `review_by` in the past gives a warning, not a failure.
- Optional: `variant_of` (the phenotype this is a variant of), `licence` (default
  `governance/platform.yml` `default_licence`).

Fill the level 2 and 3 fields before asking for the approval: `validate` fails once the approval is
recorded and the record is short. These fields do not affect an approval; rewording them keeps it.

**`definition_authority`** names the organisation responsible for the *definition* (who says what
counts as a case), as opposed to the `owner`, which maintains the code. It defaults to the owner. Its
kind fixes the provenance (`definition_levels`): a national body is national, OneLondon or LDS
london, any other organisation local. So an ICB implementing a national specification sets
`provenance: national` and `definition_authority: nhs_england`.

**`citations`** list published work the logic comes from, each with a `publisher`, `citation`,
optional `version` and `licence`, a `fidelity` and, unless `as_published`, `modifications` (what you
changed). If you change the logic of a national specification on purpose (`adapted`), it is no
longer nationally prescribed: `validate` warns until you make it your organisation's (OQ43).

See a phenotype's record in `docs/phenotypes/<id>.md`, or as JSON:

```bash
dpengine export-record --id qof.diabetes.gp
```
