# Reference: columns

Every phenotype produces the columns of its type, in this order, with these types
(`engine/dpengine/contracts.yml`, enforced by dbt model contracts). `dpengine new-definition` writes
the list into the YAML for you; never change it. After them a phenotype may add only the attributes
it declares ([`attributes`](definition.md#attributes), R45). A convergence produces the status
columns.
`engine/tests/test_docs.py` fails if a contract column or a fixed value is missing from this page.

## 📨 The envelope: every type

| Column | Type | What it holds |
| --- | --- | --- |
| `data_point_key` | varchar | A stable key for the row: a hash of the phenotype id, the patient and the type's natural key (`dp_key()`), so it survives a rebuild. It is unique within a phenotype version, not across versions: the same source record keeps its key in every version, so versions can be compared row by row. Where two versions are built together (a released and a UAT version in the UAT stream), join on `data_point_key` and `definition_version` (R57). Generated tests hold it: the pair is unique in every canonical table, and the key alone in production (`tests/generated/test_dp_canonical_*__key_unique.sql`). |
| `data_point_id` | varchar | The phenotype id (`meta.dp.id`). |
| `definition_version` | integer | The version that produced the row (`meta.dp.version`). |
| `entity_type` | varchar | What the row is about: `patient` today. |
| `entity_key` | varchar | The patient's core pseudonym. Remapped per key set when presented. |
| `derivation` | varchar | How the value was arrived at (below). |
| `confidence` | double | Optional, 0 to 1. Null when not used. |
| `lineage_evidence` | varchar | The source records behind the row, as JSON evidence sets ([lineage](../lineage.md)). Never null. |
| `lds_first_seen` | timestamp | When LDS first loaded the record(s) behind the row, from the source's load metadata. Never the build time, which would change on every rebuild. |

### `derivation`

| Value | Meaning | Who sets it |
| --- | --- | --- |
| `observed` | Recorded directly in the source: a diagnosis code, a measured weight. | The author, for most rows. A period resolved from assertions takes the derivation of the assertion that started it (R52). |
| `inferred` | Implied by other evidence: a pregnancy implied by a birth record, backdated from gestation; a record dated by its entry date because it has no clinical date. | The author. A period whose starting assertion is `inferred` is `inferred` (R52; `renal.ckd_register.gp` v2, p1). |
| `induced` | Calculated from other measures: BMI from height and weight. | The author. |
| `converged` | Combined across sources by a convergence. | The engine, on every convergence row, a pooled one's periods included: a pooled period's sources may differ in derivation, so R52 is read as applying to assertion-mode points only (to confirm: OQ62). |

The build does not check these values yet (`docs/known-gaps.md`).

## 🔁 Status (`type: status`, and status convergences)

| Column | Type | What it holds |
| --- | --- | --- |
| `status_group` | varchar | The status group (`meta.dp.status.group`). |
| `status_value` | varchar | The value, one of the group's values. |
| `clinically_first_dated` | date | The earliest clinical date of the evidence for the period. |
| `recorded_date` | date | When the source system recorded the evidence. |
| `presumed_start` | date | When the status is presumed to have started. |
| `presumed_end` | date | When it is presumed to have ended. Null while it is still true (an *open* period). |
| `end_reason` | varchar | Why it ended (below). Null while open. |
| `has_quality_flags` | boolean | True when evidence behind the period was remapped, or an ignored assertion is dated inside it ([status groups](status-group.md#transitions)). |

In `mode: assertions` each row is one piece of evidence: `presumed_start` is the clinical date,
`presumed_end` and `end_reason` are null and `has_quality_flags` is false; the engine writes the
periods.

### `end_reason`

| Value | Meaning | Set by |
| --- | --- | --- |
| `progression` | In an ordered group, a higher value replaced it (CKD stage 2 to 3). Ends the day before. | The engine. |
| `regression` | In an ordered group, a lower value replaced it. Ends the day before. | The engine. |
| `contested_or_countermanded` | In an unordered group, a different value replaced it (current smoker to ex-smoker). Ends the day before. | The engine. |
| `entity_terminated` | The patient died: ends on the date of death (`platform.yml` `death_point`). | The engine. |
| `expiry` | Its time ran out with no ending evidence (`expiry`). | The engine. |
| `terminating_clinical_event` | A terminal value ("resolved") or a clinical `ended_by` point. Ends on that date. | The engine, or a `mode: periods` author. |
| `terminating_non_clinical_event` | A non-clinical `ended_by` point: a life event. | The engine, or a `mode: periods` author. |

`departure_of_entity` (the patient left the subscriber's area) is **never** in canonical data: the
presented views add it per subscriber ([what a subscriber sees](../concepts/presentation.md)). A dbt
test on every canonical status table rejects any other value.

## 📏 Measurement

| Column | Type | What it holds |
| --- | --- | --- |
| `measurement_type` | varchar | What was measured (`body_weight`). |
| `original_value` | double | The value as recorded. Always kept. |
| `original_unit` | varchar | The unit as recorded (`lb`). |
| `std_value` | double | The value converted to UCUM or SI. |
| `std_unit` | varchar | The UCUM or SI unit of `std_value` (`kg`). |
| `numerator` | double | For a ratio: the numerator. Null otherwise. |
| `denominator` | double | For a ratio: the denominator. Null otherwise. |
| `multiplier` | double | A multiplier, where relevant. |
| `measured_at` | timestamp | When it was measured. |
| `recorded_at` | timestamp | When it was recorded. |
| `measuring_clinician` | varchar | Optional: who measured it. |
| `measuring_organisation` | varchar | Optional: the organisation responsible. |

## 🔗 Relational

| Column | Type | What it holds |
| --- | --- | --- |
| `target_entity_type` | varchar | What the patient is related to (`practice`). |
| `target_entity_key` | varchar | Its key. The patient is `entity_key`: the relationship runs from the patient to the target. |
| `relationship_type` | varchar | The relationship (`registered_with`). |
| `start_date` | date | When it started. |
| `end_date` | date | When it ended (the last day it held). Null while it continues. |

A relational phenotype declares its [cardinality](definition.md#relationship): whether a patient may
have more than one target, and a target more than one patient, on any date.

## 🧮 Accounting

A **period** over which the count or sum of events in a rolling window is the same (stage F4,
R53 to R56). The definition does not write these rows: it emits events (below), and the engine builds
the periods from them (`meta.dp.accounting`, [definition](definition.md#-accounting-settings-type-accounting)).
A patient with no row has a zero answer then (R54). `valid_from` is included and `valid_to` is not
(R56). A period's lineage is every event counted at any time in it, and its `lds_first_seen` the
earliest of theirs; its `derivation` is the events' when they all share one, else `induced` (OQ64).

| Column | Type | What it holds |
| --- | --- | --- |
| `measure` | varchar | What is tallied (`ae_attendances_12m`). |
| `window_length` | integer | The length of the rolling window (`12`). |
| `window_unit` | varchar | Its unit (`month`): `minute`, `hour`, `day`, `week`, `month` or `year`. |
| `valid_from` | timestamp | When the answer became this value: an event arrived or left the window. Included. |
| `valid_to` | timestamp | When it next changed. Not included. Null while it still holds at the end of the as-of date. |
| `tally_value` | double | The count or sum, never zero. |
| `tally_unit` | varchar | Its unit (`attendances`). |

### Events: what an accounting definition emits

One row per thing to count: the envelope, then these two columns, and nothing else.

| Column | Type | What it holds |
| --- | --- | --- |
| `event_at` | timestamp | When it happened. A date is midnight at its start: `cast(cast(arrival_date as date) as timestamp)`. |
| `event_amount` | double | What it adds, for `tally: sum` (bed days). Null for `tally: count`. |

## ✨ Constellation

| Column | Type | What it holds |
| --- | --- | --- |
| `result_kind` | varchar | What kind of result it is (below). |
| `result_value` | varchar | The flag name or segment label. |
| `result_score` | double | The score, when `result_kind` is `score`. |
| `valid_from` | date | When the result became true. |
| `valid_to` | date | When it stopped. Null while it holds. |

### `result_kind`

| Value | Meaning | Example |
| --- | --- | --- |
| `flag` | A yes: the patient meets the criteria. `result_value` names the flag. | `diabetes_with_frequent_ae`. |
| `segment` | The patient's segment in a segmentation. `result_value` is the label. | "Long-term condition, high use". |
| `score` | A number: `result_score` holds it. | A risk score. |

The build does not check these values yet (`docs/known-gaps.md`).

## 🕐 Latest: `dp_latest` and `dp_canonical_latest`

Stage F5 (R49, R50): each current patient's latest data point per phenotype version, in one shape for
every type (`contracts.yml`, `latest`). The envelope without `lineage_evidence`, then:

| Column | Type | Status | Measurement | Relational | Accounting | Constellation |
| --- | --- | --- | --- | --- | --- | --- |
| `data_point_type` | varchar | `status` | `measurement` | `relational` | `accounting` | `constellation` |
| `value_kind` | varchar | `status_group` | `measurement_type` | `relationship_type` | `measure` | `result_kind` |
| `value` | varchar | `status_value` | the ratio as recorded, `numerator/denominator` (`6/9`, `1/64`), or null | `target_entity_key` | null | `result_value` |
| `value_number` | double | null | `std_value` | null | `tally_value` | `result_score` |
| `value_unit` | varchar | null | `std_unit` | `target_entity_type` | `tally_unit` | null |
| `valid_from` | timestamp | `presumed_start` | `measured_at` | `start_date` | `valid_from` | `valid_from` |
| `valid_to` | timestamp | `presumed_end` | null | `end_date` | `valid_to` (null) | `valid_to` |
| **latest row** | | latest `presumed_start`, open or ended | latest `measured_at`, then `recorded_at` | of each `relationship_type`: one holding on the as-of date first, then the latest `start_date` on or before it (an undated start counts as open) | the period holding at the end of the as-of date, or none | latest `valid_from` |

Then `attributes` and the registry columns. Ties go to the higher `data_point_key`; a null date comes
last, on DuckDB and Snowflake alike. The PMI's columns
are named from this shape ([`pmi`](definition.md#pmi)).

## 🔧 Columns the engine adds

Canonical tables add `attributes`: the phenotype's declared attributes packed into one column
(VARIANT on Snowflake, JSON on DuckDB; null when it declares none). Read one with
`dp_attr(attributes, '<name>', '<type>')`; the presented views carry the column as it is. They also
add, from the definition: `definition_provenance`, `definition_owner`,
`definition_lifecycle`, `definition_role` and `definition_visibility`. Presented views add
`departure_closed`: true when the subscriber's view closed the period because the patient left its
area (an accounting period then ends at midnight at the end of the departure date). The date each
type is tested against that departure (its *visibility bound*) is `presumed_start` (status),
`measured_at` (measurement), `start_date` (relational), the date of `valid_from` (accounting) and
`valid_from` (constellation): a point is shown when that date is on or before the end of the
patient's relationship with the subscriber.
