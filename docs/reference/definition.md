# Reference: a phenotype definition (`meta.dp`)

Every setting a phenotype definition can carry, what each value means, and what it changes. A
definition is two files in `models/definitions/<owner>/<domain>/<id_underscored>/`: the SQL model and
a dbt properties YAML that holds `meta.dp`. For how to write one, see the
[authoring guide](../authoring-guide.md); for the words, the [glossary](../glossary.md).

`dpengine validate` checks every setting here against `engine/dpengine/dp_meta.schema.json` and the
rules named below. `engine/tests/test_docs.py` fails if a setting or a fixed value in the schema is
missing from this page.

## 📄 The properties file around `meta.dp`

```yaml
version: 2                       # dbt's properties-file version: always 2
models:
  - name: lifestyle_smoking_gp   # the model name: the id with dots as underscores, _vN above version 1
    description: "..."           # optional, free text; not part of the approved content
    config:
      contract: {enforced: true} # required: dbt enforces the column contract
      group: org_nel             # partner organisations only: dbt group org_<owner>
      meta:
        dp: { ... }              # the settings on this page
    columns: [ ... ]             # the type's contract, in order (reference/columns.md)
```

Nothing else may sit in the file: no `sources:`, no hooks, no materialisation or schema settings,
and no Jinja (`docs/checks.md`, "Guards on partner SQL"). `config` may hold only `contract`, `group`,
`meta`, `tags` and `docs`.

## 🧭 How to read this page

Settings are grouped by what they are for. Each has: what it is in plain words, whether it is
required, and, where it takes a fixed set of values, a table of each value with its meaning and its
effect. **Part of the approved content** means the setting is in the hash an approval records and
the freeze protects ([change control](../concepts/change-control.md)): changing it on a released or
approved version is refused, so it needs a new version. Descriptive settings are not part of it.

- **Part of the approved content:** `id`, `type`, `version`, `owner`, `role`, `sources`, `inputs`,
  `terminology` (with the codes of each pinned version), `supersedes`, `time_columns`, `status`
  (with the pinned group version's file), `converges`, `converge` (with the pinned component
  versions), and the SQL itself (comments and spacing aside).
- **Descriptive:** `lifecycle`, `description`, `visibility`, `pmi`, `provenance`,
  `definition_authority`, `name`, `purpose`, `intended_users`, `coverage`, `contact_role`,
  `limitations`, `variant_of`, `effective_from`, `review_by`, `licence`, `citations`.

## 🪪 Identity

### `id`

The phenotype's identifier, shared by all its versions. Dotted snake_case. Required.

- LDS-owned: `<domain>.<name>[.<more>]`, for example `qof.diabetes.gp`; the folder is
  `lds/<domain>/`.
- Owned by a partner organisation: `<owner>.<domain>.<name>`, for example
  `nel.segmentation.diabetes_frequent_ae`; the folder is `<owner>/<domain>/`.
- The model name is the id with dots as underscores (`qof_diabetes_gp`), plus `_vN` above version 1.

### `type`

What shape of data point the phenotype produces. Required. Each type has its own column contract
([columns](columns.md)) and canonical table.

| Value | Meaning | Effect |
| --- | --- | --- |
| `status` | A state of a patient over a period: from `presumed_start` to `presumed_end` (null while it is still true). "Has diabetes", "current smoker". | Lands in `dp_canonical_status`. Needs a `status` block. |
| `measurement` | A value measured at a moment: "weight 82.5 kg on 3 May". | Lands in `dp_canonical_measurement`. Keeps the original value and unit beside the standardised one. |
| `relational` | A dated relationship between the patient and another entity: "registered with practice X from 2015". | Lands in `dp_canonical_relational`. |
| `accounting` | A count or sum over a rolling window, as periods: "3 A&E attendances in the past 12 months, from 9 September until 10 January". | The SQL emits events; the engine builds the periods (`<model>__periods`), which land in `dp_canonical_accounting`. Needs an `accounting` block. |
| `constellation` | A combination of different concepts, built from other phenotypes: "on the diabetes register *and* 2+ A&E attendances". An OLAF composite phenotype. | Lands in `dp_canonical_constellation`. Must list what it reads in `inputs`. |
| `convergence` | One concept combined across sources: diabetes from GP, hospital and community records. An OLAF composite phenotype. | Its SQL is generated, never written. Needs `converges` and `converge`. Lands in the table of the type it converges (status), with `derivation = converged`. |

### `version`

The version number of this definition, an integer from 1. Required. Each version is its own model
(`_vN` above 1) and its own pair of files. A change of logic to a released or approved version is a
new version (`dpengine new-version --id <id>`); see [change control](../concepts/change-control.md).

### `owner`

The partner organisation that maintains the code (`governance/organisations.yml`). Required. It
sets the folder, who reviews the files (CODEOWNERS) and the pull request scope (`owner:<org>`).
`lds` means LDS maintains it for every subscriber. Ownership is not provenance: an ICB may own a
phenotype of national provenance.

### `provenance`

OLAF's provenance: the level of the body responsible for the *definition* (who says what counts as a
case). Required. It must match the kind of the `definition_authority` (`governance/platform.yml`
`definition_levels`).

| Value | Meaning | Effect |
| --- | --- | --- |
| `national` | Prescribed nationally: QOF business rules, a national data set. | The definition authority must be a national body (`nhs_england`). A warning unless a citation of that body has a national-fidelity value (`as_published` or `equivalent`). Release may need a minimum level once `release_requires_level` is on. |
| `london` | Defined across London: by LDS or OneLondon. | The definition authority must be `lds` or a regional body. |
| `local` | Defined by one organisation for its own use. | The definition authority must be another kind of organisation (an ICB, a provider, ...). |

A draft version shows as `draft` in OLAF's label (catalogue, phenotype page, `export-record`),
whatever this setting says: OLAF has a "draft" provenance and this repository maps it to
`lifecycle: draft` (R24).

### `definition_authority`

The organisation responsible for the definition, when that is not the owner: for example
`nhs_england` for an LDS implementation of a QOF rule. Optional; defaults to `owner`. Its kind fixes
the provenance (above).

### `name`, `purpose`, `description`

`name` (required): a short human name, "Diabetes (QOF rule, GP records)". `purpose` (required): what
it identifies and why. `description` (optional): any further note. All three are descriptive: not
part of the approved content.

## 🚦 Where it is built and who sees it

### `lifecycle`

Where this version is built. Required. Separate from assurance (how far it is trusted).

| Value | Meaning | Effect |
| --- | --- | --- |
| `draft` | Work in progress. | Built only on a developer's machine and in pull request checks. In no canonical table, so no subscriber sees it. May read inputs of any lifecycle except `retired`. Freely editable unless it has an approval. |
| `uat` | Ready for user acceptance testing. | Built in the UAT stream (`dp_canonical_*_uat`, presented `*_uat` views). May read `uat` or `released` inputs. |
| `released` | In production. | Built in production and UAT. At most one released version per id. May read only `released` inputs. Frozen: what it computes cannot change. |
| `retired` | No longer built. | Built nowhere; still listed in the registry and catalogue. Nothing that is built may read it, so its readers move first. |

### `role`

Whether the phenotype is a building block of a convergence or stands on its own. Optional; default
`standalone`.

| Value | Meaning | Effect |
| --- | --- | --- |
| `standalone` | A phenotype in its own right. | Carried as `definition_role` in canonical and presented rows. May not be hidden. |
| `component` | One source's view of a concept that a convergence combines ("diabetes in GP records"). | Carried as `definition_role`. May be `hidden`. |

### `visibility`

Whether subscribers see the phenotype's own rows. Optional; default `visible`. Descriptive for the
approval, but it changes what is presented.

| Value | Meaning | Effect |
| --- | --- | --- |
| `visible` | Subscribers see it. | Its rows are in the presented views. |
| `hidden` | A building block only. Allowed for `role: component` only. | Its rows stay in the canonical table (so the convergence can read them) but are left out of every presented view. |

### `compute`

The warehouse size class its models run on: the definition's own model and every model the engine
generates from it (status steps and periods, accounting periods, a convergence's SQL). Optional;
without one, the build's default warehouse. The platform maps each class to a warehouse per
environment (`DP_WAREHOUSE_XS` to `DP_WAREHOUSE_2XL`); where a class's variable is unset, and always
on the `pr` target (untrusted SQL), there is no switch. A definition never names a warehouse. How it is run, not what it computes: outside the approval hash, so it may be
changed on a frozen version. Choose the smallest class that builds in time; who may choose the large
classes is OQ66.

| Value | Meaning | Effect |
| --- | --- | --- |
| `xs` | Extra small. | Switches to the `xs` warehouse (`DP_WAREHOUSE_XS`) for this model on Snowflake, except on the `pr` target. |
| `s` | Small. | As above, the `s` warehouse. |
| `m` | Medium. | As above, `m`. |
| `l` | Large. | As above, `l`. |
| `xl` | Extra large. | As above, `xl`. |
| `2xl` | Double extra large. | As above, `2xl`. |

### `present`

How the phenotype is presented. Optional. One setting so far:

- `present.own_view`: give the phenotype a secure view of its own in `dp_phenotypes`
  (`dp_phenotypes_uat` in the UAT stream), even though it declares no attributes. `true` or
  `false`, default `false`. A phenotype that declares attributes always gets one. Stage F2
  ([presentation](../concepts/presentation.md#-a-view-per-phenotype)).

```yaml
present:
  own_view: true
```

Each stream decides by the version it builds (R58): the production view follows the released
version, the UAT view the latest UAT or released version. A hidden phenotype gets no view. It is
presentation, not logic: changing it on a released version needs no new version and changes no
approval hash.

`validate` checks that:

- a released id keeps its committed production view: a change that would remove it (switching
  `own_view` off, releasing a version without a view, hiding it) is refused while a version of the
  id is released, by `generate` (which will not delete the file) as well as `validate`. Versions built nowhere (drafts) do not count; retiring the id removes the view;
- `own_view` is not set on a hidden phenotype, where it would have no effect;
- the names of the views generate will write (`dp_<id>` in production, `dp_<id>_uat` in UAT) are
  unique and clash with no other model (`a.b_c` and `a_b.c`, or `x.y`'s UAT view and `x.y_uat`'s
  production view, are refused);
- `models/phenotypes/` holds only the views dpengine writes: any other file there (of any kind) is
  reported, and
  `generate` neither removes nor overwrites it.

### `pmi`

Promote a phenotype into the PMI, one row per current patient (stage F5, R51). Optional. Each stream
promotes the version it builds: production the released version, UAT the latest UAT or released
version, and only if that version sets `pmi`. The PMI is built only from the patient's latest data
point ([`dp_latest`](../concepts/presentation.md#-latest-data-points-and-the-pmi)); a status column
shows the latest period only while it is open, and is null once it has ended. An accounting column
shows 0 when no period holds at the as-of date (no period means a count of zero), with its measure and
unit in `value_kind` and `value_unit`; its `valid_from` is then null. A subscriber that opted out of the
phenotype, or may not see it under the use filter, sees its columns null.

- `promote` (required in the block): `true` to add it.
- `columns`: which columns to add, each named `<id_underscored>__<column>`. Default
  `[value_number, valid_from]` for measurement and accounting, `[value, valid_from]` for the rest.
  Each is one of the latest shape's columns below that the type fills, or the name of one of the
  phenotype's declared [attributes](#attributes). A column the type never fills (`value` on
  accounting, `value_number` on status, `valid_to` on status) is refused.

| `columns` value | Meaning |
| --- | --- |
| `value` | The value as text: `status_value` (status), the ratio as recorded such as `6/9` (measurement, R60), `target_entity_key` (relational), `result_value` (constellation). |
| `value_number` | The value as a number: `std_value` (measurement), `tally_value` (accounting), `result_score` (constellation). |
| `value_unit` | Its unit: `std_unit`, `tally_unit`. |
| `value_kind` | What the value is: the status group, `measurement_type`, `measure` or `result_kind`. |
| `valid_from` | When the value started to hold: `presumed_start`, `measured_at`, `valid_from`. |
| `valid_to` | When it stops holding; null while it holds (always null for a status column). |
| an attribute name | The attribute's value on the latest row. |

A relational phenotype is promoted only if its [`relationship.cardinality`](#relationship) gives
a source one target on any date (`one_to_one` or `many_to_one`, R59) and it emits one
`relationship_type` (the generated cardinality test fails otherwise); its column shows the target
(`value`, such as the practice code) while the relationship holds on the as-of date (started on or
before it, or undated; ended on or after it), and null otherwise. A constellation column likewise
shows a result only while it holds. Not on a hidden phenotype (it is not presented). `dpengine validate` refuses either, an
unknown column and a repeated one.
Changed in stage F5: the status-only values `status_value`, `presumed_start` and
`clinically_first_dated` became `value`, `valid_from` and no equivalent.

## 📥 What it reads

### `sources`

The source tables the SQL reads with `source()`, as `<source>.<table>` (`olids.observation`).
Required when the SQL reads a source. `dpengine validate --manifest` (in `make build`) fails if the
list and the SQL disagree. Part of the approved content.

### `inputs`

The phenotypes a constellation reads with `ref()`, by id. Required for constellations. The versions
read are those in the `ref()` model names: `ref('qof_diabetes_register')` is version 1,
`ref('qof_diabetes_register_v2')` version 2. Validation checks each exists, is built where this
version is built, and that the list equals the SQL's `ref()`s.

### `terminology`

The value sets the SQL reads with `{{ dp_value_set('<id>') }}`, each pinned to a version: a list of
`{value_set: <id>, version: "<v>"}`. Both keys required: `value_set` is the value set's id, `version`
the pinned version, a string. Validation checks
that the pins equal the calls, that each version exists and that this owner may use the value set.
The codes of each pinned version are part of the approved content. See [value sets](value-set.md).

### `supersedes`

LDS-owned phenotypes only: the ids of partner organisations' phenotypes this one adopts for London.
Recorded in the registry and the exported record; validation checks each names an existing
partner-owned phenotype. It does not retire the superseded phenotype: its owner does that.

### `variant_of`

The id of the phenotype this one is a variant of (a different threshold, a narrower population).
Optional, descriptive; validation checks the id exists.

## 🔁 Status settings (`type: status`)

### `status`

Required for `type: status`. Says which status group the values come from and how periods are
built.

### `status.group`

The status group: its values and its rules ([status groups](status-group.md)). Required. In
`mode: assertions` it names a group file in `status_groups/`; in `mode: periods` it is a label
written to `status_group`.

### `status.group_version`

The version of the group file this phenotype version follows: `status_groups/<owner>/<id>/v<N>.yml`.
Required in `mode: assertions`; rejected otherwise (only a group file has versions). Part of the
approved content.

### `status.mode`

Who builds the periods. Optional; default `periods`.

| Value | Meaning | Effect |
| --- | --- | --- |
| `assertions` | The SQL emits one row per evidencing record (an *assertion*: patient, value, date). Recommended. | The engine builds the periods and applies every ending: changes of value, terminal values, `ended_by`, expiry and death, plus the group's implausible-evidence rules, with flags in `dp_quality_flags`. Each row must have `presumed_end` and `end_reason` null and `has_quality_flags` false. |
| `periods` | The SQL writes the periods and end reasons itself (legacy; the QOF diabetes examples). | The engine applies nothing: no contesting across phenotypes, no death, no expiry. `ended_by`, `end_precedence` and `expiry` are rejected. |

### `status.ended_by`

Other status phenotypes whose start ends this one: "a CKD resolved record ends CKD". Optional;
`mode: assertions` only. Each entry is `{id, version, reason}`: `id` is the ending phenotype,
`version` pins it, like an input, and `reason` is one of the values below. An LDS-owned phenotype may list only LDS-owned enders; a partner
organisation's may list LDS-owned ones or its own. The period ends **on** the date the ender starts.

| `reason` value | Meaning | Effect |
| --- | --- | --- |
| `terminating_clinical_event` | A clinician-led event ended it: treatment, a procedure, a clinical decision. | The ended period gets this `end_reason`. |
| `terminating_non_clinical_event` | A life event or accident ended it. | The ended period gets this `end_reason`. |

The other end reasons are applied by the engine itself and cannot be given here.

### `status.end_precedence`

When several end events fall on one date, the reason listed first wins. Optional; default the
group's `end_precedence`, else the order below. A list of end reasons, each at most once.

| Value | Meaning |
| --- | --- |
| `entity_terminated` | The patient died (the platform's death point). |
| `terminating_clinical_event` | A terminal value of the group was asserted, or a clinical `ended_by` point started. |
| `terminating_non_clinical_event` | A non-clinical `ended_by` point started. |
| `progression` | In an ordered group, a move up (stage 2 to stage 3). |
| `regression` | In an ordered group, a move down. |
| `contested_or_countermanded` | In an unordered group, a different value (current smoker to ex-smoker). |
| `expiry` | The period's time ran out with no ending evidence. |

Effect, today: only end events compete on a date, and they come from three places: a terminal value
(`terminating_clinical_event`), an `ended_by` start (its `reason`) and death (`entity_terminated`).
So only the order of those three reasons changes anything. A change of value and an expiry are
applied before end events on the same date, wherever they are listed. Example: CKD resolved and the
patient's death recorded on the same day: with the default order the period ends with
`entity_terminated`; listing `terminating_clinical_event` first makes it `terminating_clinical_event`.

### `status.expiry`

How long a period lasts when no ending evidence arrives. Optional; `mode: assertions` only. Either
`null` (no expiry) or `{days: N, from: start | last_evidence}`, both keys required. The period ends
on the anchor date plus `days`, if that comes before the next event and before the as-of date.

| `from` value | Meaning | Effect | Example |
| --- | --- | --- | --- |
| `start` | A fixed duration from onset. | More evidence during the period does not extend it. | Pregnancy, 300 days: codes on 10 Jan and 1 Jun 2024 still expire on 5 Nov 2024. |
| `last_evidence` | True while it keeps being recorded. | Every new record of the value restarts the clock. | `social.homeless.gp` version 1 (retired), 365 days: records on 10 Jan 2024 and 1 Jan 2025 last until 1 Jan 2026 (version 2 does not expire, R77). |

The choice also changes how the engine runs: expiry from the start needs the full step-by-step
resolution (`recursive`); from the last evidence it can often run in one pass
([status resolution](../concepts/status-resolution.md)).

### `status.contesting_groups`, `status.expiry_days`, `status.direction`

> [!WARNING]
> Legacy settings of `mode: periods`, kept so the QOF examples still validate. They are rejected in
> `mode: assertions`, where the group file replaces them. **They change nothing in the build**: do not
> use them in a new definition.

- `contesting_groups`: the groups whose values contest this one. Must include `status.group`.
  Otherwise not used by the build.
- `expiry_days`: a number of days, or null. Checked for shape only; it does **not** expire anything.
- `direction`: free text describing which way the status moves. Checked for shape only.

## 🔗 Relational settings (`type: relational`)

### `relationship`

Required on a relational phenotype; refused on any other. Outside the approval hash: it changes no
row, and a generated test checks it.

- `cardinality` (required): how many targets a source entity (the patient, `entity_key`) may have,
  and how many sources a target may have, **on any one date**, within one `relationship_type` (R59).

| `cardinality` | A source has | A target has | Example | Checked by `tests/generated/test_<model>__cardinality.sql` | In the PMI |
| --- | --- | --- | --- | --- | --- |
| `many_to_one` | one target | many sources | patient registered with a practice; patient resident in an LSOA | no source with two targets on one date | yes |
| `one_to_one` | one target | one source | (a spouse) | both | yes |
| `one_to_many` | many targets | one source | (a mother and her babies) | no target with two sources on one date | no |
| `many_to_many` | many targets | many sources | patient on several caseloads | nothing | no |

Two rows overlap when one starts on or before the other's `end_date` (included; a null start or end
is open) and the other starts on or before its. Rows with the same target do not break a side of one.

```yaml
relationship: {cardinality: many_to_one}   # one practice per patient on any date
```

A target that is a patient (`target_entity_type: patient`) is refused by
`tests/test_no_patient_targets.sql` until presentation remaps it ([known gaps](../known-gaps.md), 25).

## 🧮 Accounting settings (`type: accounting`)

An accounting definition emits **events**, one row per thing to count: the envelope, then
`event_at` (when it happened, a timestamp; midnight for a date) and `event_amount` (what it adds,
for `tally: sum`; null for `count`). The engine builds the **periods** over which the answer, the
count or sum of the events in the rolling window, is the same: an event counts from `event_at` up
to, not including, `event_at` plus the window. Periods with a zero answer are not stored, and the
period still holding at the end of `dp_as_of_date` is open. See
[accounting periods](../design/accounting-periods.md) and the [columns](columns.md#-accounting).

### `accounting`

Required for `type: accounting`, rejected for any other type. Part of the approved content.

```yaml
accounting:
  measure: ae_attendances_12m
  window: {length: 12, unit: month}
  tally: count
  tally_unit: attendances
```

### `accounting.measure`

What is tallied, in lower case with underscores (`ae_attendances_12m`). Written to `measure`.
Required.

### `accounting.window`

The rolling window: how long an event counts for. Required. Written to `window_length` and
`window_unit`.

### `accounting.window.length`

The number of units, an integer from 1. Required.

### `accounting.window.unit`

The unit of the window. Required. The window is added to each event with the platform's date
arithmetic, so a month from 31 January is the end of February on both DuckDB and Snowflake.

| Value | Meaning | Effect |
| --- | --- | --- |
| `minute` | Minutes. | For events with a time of day ("doses in the past 90 minutes"). |
| `hour` | Hours. | As above. |
| `day` | Days. | |
| `week` | Weeks of 7 days. | |
| `month` | Calendar months. | |
| `year` | Calendar years. | |

### `accounting.tally`

How events make the answer. Required.

| Value | Meaning | Effect |
| --- | --- | --- |
| `count` | The number of events in the window. | `event_amount` is ignored. |
| `sum` | The sum of `event_amount` over the events in the window. | Events with a null `event_amount` are left out. Also for a count rolled up to one row per patient per day ([authoring guide](../authoring-guide.md#high-volume-sources-roll-up-to-one-row-per-patient-per-day)). |

### `accounting.tally_unit`

The unit of the answer (`attendances`, `bed_days`). Written to `tally_unit`. Required.

### `accounting.incremental`

Whether the definition reads only the source rows loaded since the last build. Optional; default
`false`. With `true`, the SQL must filter on the source's load column with the hook, and only then,
compare with `>=` on a column the definition also gives as `lds_first_seen`, and emit one row per
source record (no `group by`, `select distinct`, `qualify`, `having`, window or `dp_lineage_json()`):

```sql
cast(loaded_at as timestamp) as lds_first_seen,
...
where loaded_at >= {{ dp_since() }}
```

The engine keeps every event in `<model>__events` and rebuilds the periods only for the patients
that new rows, or the move of the as-of date, touch. A row deleted from the source needs a full
refresh, of the definition and its generated models together (the store refuses one on its own). See
[accounting at scale](../design/accounting-at-scale.md#3-the-incremental-hook-optional-per-definition).
Part of the approved content, like the SQL that uses it: adopt it in a new version.

## 🔀 Convergence settings (`type: convergence`)

### `converges`

The type a convergence combines. Required for convergences. Only one value today.

| Value | Meaning | Effect |
| --- | --- | --- |
| `status` | It combines status phenotypes. | Its output has the status contract and lands in `dp_canonical_status` with `derivation = converged`. |

### `converge`

Required for convergences: which components, and the rule that combines them.

### `converge.components`

The per-source phenotypes it combines, each `{id, version}` plus, for `rule: pooled`, an optional
`can_reopen`. Required. `id` is the component phenotype; `version` pins the component (part of the approved content). **Order
matters for `pooled`:** the list is the rank, so on the same day the first-listed source wins.

`can_reopen` (`pooled` only; default `true`):

| Value | Meaning | Effect |
| --- | --- | --- |
| `true` | This source's evidence may start, confirm or reopen the status. | Its assertions are applied like any other. |
| `false` | This source may start the status for a patient with no history in the point, and may confirm or change an open period, but may not start one once the patient has history there: after an ending by any source, its own included, or an expiry. | A record from it while no period is open, for a patient with history, is refused (`not_reopened` in the steps; not flagged). Example: hospital records carry chronic conditions forward, so an APC CKD code after a GP "resolved" does not reopen CKD (`renal.ckd_register`, patient p22). |

### `converge.rule`

How the components combine. Required.

| Value | Meaning | Effect | Example (`qof.diabetes.*`, patient p2: SUS from 2019-01-15, CSS from 2019-02-20, GP from 2021-05-05) |
| --- | --- | --- | --- |
| `any_of` | True while **any** source says so. | The union of the components' periods. | `qof.diabetes.register`: from 2019-01-15. |
| `min_n` | True while at least `n` sources say so at once. | Needs `n`. | `qof.diabetes.register_min2` (`n: 2`): from 2019-02-20. |
| `all_of` | True only while **every** source says so at once. | The overlap of all components' periods. | `qof.diabetes.register_all`: from 2021-05-05. |
| `pooled` | Any source can start, change or end the status. | The components' assertions are pooled and resolved once, by the engine, with the group's rules, in rank order. Components must be `mode: assertions` in the same group version. Needs `group` and `group_version`. | `lifestyle.smoking`: GP, CSDS and MHSDS records of smoking status form one history. |

`any_of`, `all_of` and `min_n` work on one value; validation rejects them for a group with several
values (converging "current smoker" and "ex-smoker" separately would leave a patient both at once).
See [convergence](../concepts/convergence.md).

### `converge.n`

For `rule: min_n`: how many sources must agree at once. An integer of at least 2.

### `converge.output`

For `any_of`, `all_of` and `min_n`: the `status_group` and `status_value` written on the output rows
(both required), for example `{status_group: diabetes, status_value: register}`.

### `converge.group`, `converge.group_version`

For `rule: pooled`: the status group file and version the convergence and all its components
follow. Rejected for the other rules. Part of the approved content.

### `converge.start_from`

For `rule: pooled`: which date starts a period that several sources evidence. Optional; default
`earliest`.

| Value | Meaning | Effect |
| --- | --- | --- |
| `earliest` | The first evidence starts it. | The usual reading: the status began when it was first recorded anywhere. |
| `highest_rank` | The best-ranked source that has evidence gives the start date. Terminal groups only. | For the date of death: a hospital record often arrives first, but the civil registration is authoritative, so its date wins when it arrives, and the period's date moves on the next full build. |

### `converge.ended_by`

For `rule: pooled`: other status phenotypes whose start ends the pooled status, exactly as
[`status.ended_by`](#statusended_by). Each entry is `{id, version, reason}`: `id` is the ending
phenotype, `version` pins it, `reason` is one of:

| `reason` value | Meaning | Effect |
| --- | --- | --- |
| `terminating_clinical_event` | A clinician-led event ended it. | The ended period gets this `end_reason`. |
| `terminating_non_clinical_event` | A life event or accident ended it. | The ended period gets this `end_reason`. |

### `converge.end_precedence`

For `rule: pooled`: the order of end reasons when several end events fall on one date, exactly as
[`status.end_precedence`](#statusend_precedence), where the effect is described.

| Value | Meaning |
| --- | --- |
| `entity_terminated` | The patient died. |
| `terminating_clinical_event` | A terminal value, or a clinical `ended_by` point started. |
| `terminating_non_clinical_event` | A non-clinical `ended_by` point started. |
| `progression` | A move up an ordered group. |
| `regression` | A move down an ordered group. |
| `contested_or_countermanded` | A different value in an unordered group. |
| `expiry` | The period's time ran out. |

### `converge.expiry`

For `rule: pooled`: how long the pooled status lasts with no ending evidence, exactly as
[`status.expiry`](#statusexpiry): `null`, or `{days, from}` with `days` a whole number of days and
`from` one of:

| `from` value | Meaning | Effect |
| --- | --- | --- |
| `start` | A fixed duration from onset. | More evidence does not extend it. |
| `last_evidence` | True while it keeps being recorded. | Every new record, from any source, restarts the clock. |

## ➕ Columns of its own

### `attributes`

Extra columns this phenotype emits after its type's contract columns, in the order listed.
Optional. Each phenotype still produces the whole contract first; attributes are the only columns
it may add (R45). The model's SQL selects them as plain typed columns, and the properties file lists
them under `columns:` after the contract columns, with the same types. The canonical table packs
them into its one `attributes` column (VARIANT on Snowflake, JSON on DuckDB), so the table's shape
never changes (R46); macro `dp_attr()` reads one back.

Never on a convergence, which the engine generates. On a status phenotype each attribute also
declares `take` (stage F3, R47), because the engine builds periods from assertions.

Each attribute has:

- `attributes.name` (required): the column name, lower case with underscores. It may not clash with
  a contract or canonical column (`attributes`, `definition_owner`, ...). A boolean's name is a yes/no
  question (`is_…`, `has_…`). Names ending `_name`, `_text` or `_notes` are refused: attributes are
  presented to subscribers, so no free text and no names of people or staff.
  Names that are reserved SQL words (such as `order`, `group`, `values`, `left`, `current_date`) are
  refused: the name is written into SQL unquoted. The list is `_SQL_RESERVED` in
  `engine/dpengine/validate.py`.
- `attributes.data_type` (required): one of the portable types below.
- `attributes.description` (required): what the column means, for the phenotype page and the
  subscriber.
- `attributes.values` (optional, varchar only): the permitted values, each with its meaning. A
  generated test (`tests/generated/test_<model>__attribute_values.sql`) fails any row holding another
  value. Each value must be text: quote any YAML would read as a boolean or a number (`"yes"`,
  `"no"`, `"on"`, `"1"`).
- `attributes.take` (required on status phenotypes, refused on others): which assertion a period
  takes the value from. Within an id a later version may not change it: the column would change
  meaning. One record must give one assertion per date and value (a generated test,
  `test_<model>__one_assertion_per_record.sql`, fails two that differ), so the period's values never
  depend on string order.

| `take` value | Value from | In a period a subscriber's departure closed |
| --- | --- | --- |
| `start` | The assertion that started the period. | As it is. |
| `end` | The assertion that ended it: the next value's (progression, regression, contested) or the terminal value's. Null when the engine ended it (expiry, death, `ended_by`) or it is open. | Null: the assertion that ended it came after the departure. |

Whatever `take` says, a date or timestamp attribute later than the subscriber's closure date is
shown as null to that subscriber. A status phenotype in `mode: periods` writes each attribute
itself, and still declares `take`, so presentation knows which to close. A third value, `latest`, is
a [future opportunity](../future-opportunities.md). `derivation` follows the same rule as `start`:
a resolved period takes that of the assertion that started it (R52).

| `data_type` value | Meaning |
| --- | --- |
| `varchar` | Text: a code or a label. Use `values` to fix the list. |
| `integer` | A whole number. |
| `double` | A number with a fraction. |
| `date` | A calendar date. |
| `timestamp` | A date and time. |
| `boolean` | Yes or no. |

Attributes are part of the approved content: the freeze covers each attribute's name, type and
permitted values (not its description). Within an id, attributes are only ever added: a later
version keeps every attribute of the earlier ones with the same type, in the same order, and lists
new ones after them (R48), so the phenotype's view keeps its columns. Removing, retyping or
reordering one needs a new id. Example (`clinical.body_weight` v2, the stage F1 worked example):

```yaml
attributes:
  - name: is_converted_from_imperial
    data_type: boolean
    description: "True when the weight was recorded in pounds and converted to kilograms."
```

A status example (`renal.ckd_register.gp` v2, the stage F3 worked example; tests
`tests/test_status_attributes_ckd_register.sql` and `tests/test_phenotype_view_ckd_register.sql`):

```yaml
attributes:
  - name: ckd_stage
    data_type: varchar
    take: start
    description: "The CKD stage coded by the record that started the period."
    values: {"3a": "Stage 3a", "3b": "Stage 3b", "4": "Stage 4", "5": "Stage 5"}
  - name: recorded_on
    data_type: date
    take: start
    description: "When the record that started the period was entered in the GP system."
  - name: resolution_code
    data_type: varchar
    take: end
    description: "The SNOMED code of the resolved record that ended the period."
```

Patient p3 had stage 3a from 2021-03-03, entered on 2023-09-15, and a resolution on 2024-05-05; they
left NEL for SEL on 2023-06-30. SEL sees the period to 2024-05-05 with all three values. NEL sees it
closed at 2023-06-30 (`departure_of_entity`), `ckd_stage` 3a, `recorded_on` null (after the
departure) and `resolution_code` null (`take: end`).

## 📅 Columns that name dates

### `time_columns`

Optional: the source columns that supply `clinical_date` and `recorded_date`. Checked for shape
only; the build does not read them (the SQL selects the dates itself). Kept for the manifest design
in `docs/design/requirements.md`.

## 📝 The minimum record (OLAF 1, section 9)

Descriptive fields: not part of the approved content, so rewording them never disturbs an approval.
Which are required grows with the phenotype's assurance level (`governance/platform.yml`
`minimum_record`); see [assurance](../concepts/assurance.md).

### `intended_users`

Who it is for. Required from level 2.

### `coverage`

Which patients and records it can see ("patients registered with a London GP practice"). Required
from level 2. OLAF calls this "scope"; here `scope` means what an approval covers.

### `contact_role`

A team or role to contact, never a person's email (the repository is public; validation rejects an
email). Required from level 2.

### `limitations`

What it does not do or gets wrong. Required from level 3.

### `effective_from`, `review_by`

Dates, `'YYYY-MM-DD'`: when this version applies from, and when it should be reviewed. Required from
level 3. A `review_by` in the past gives a warning, never a failure.

### `licence`

The licence of the record. Optional; default `governance/platform.yml` `default_licence`.

### `citations`

Published work the logic comes from. Optional (whether level 3 requires one is OQ43). Each entry:

- `publisher` (required): one of `governance/platform.yml` `citations.publishers` (for example
  `nhs_england`, `nice`, `opensafely`);
- `citation` (required): what was cited;
- `version` (optional): the version of the publication;
- `licence` (optional): its licence;
- `fidelity` (required) and `modifications`: below.

| `fidelity` value | Meaning | Effect |
| --- | --- | --- |
| `as_published` | Implemented exactly as published. | `modifications` may be left out. Counts as national evidence for a national phenotype. |
| `equivalent` | The same cases, translated to our data (for example QOF rules on OLIDS). | `modifications` required. Counts as national evidence. |
| `adapted` | Deliberately changed. | `modifications` required. Does not count as national evidence: a national phenotype citing only this warns (OQ42, OQ43), because a changed rule is no longer nationally prescribed. |
| `inspired_by` | Loosely based on it. | `modifications` required. Not national evidence. |

The values are configuration (`governance/platform.yml` `citations`), placeholders until OLAF agrees
(OQ43).
