# Changelog

## Unreleased
- Dependencies: dbt-duckdb 1.11.1 to 1.12.0 (`requirements.txt`).
- R84: `source('pds', ...)` reads lds.transform.conformed's PDS tables (`patient_practice_history`,
  `patient_lsoa_history`, `person`), whose enforced contracts carry every column read here; `person`
  is no longer a placeholder. R83 clarified: the commissioner is PDS's on current boundaries (the
  conformed layer's D9). New OQ84: which account the conformed PDS tables are in, if commissioning
  data is ingested into its own accounts. PDS's database is `data_store_registry` today. R82
  clarified: in CDS datasets `Person_ID` is mapped to `sk_patient_id` through each dataset's
  `bridging` table, unless NECS has applied it (conformed D11). No behaviour change.
- R83 (was OQ83): residence in the entitlement timeline takes the commissioner PDS derives from the
  postcode (`commissioner_code` on `pds.patient_lsoa_history`) in place of the current LSOA-to-ICB
  mapping, until one is established. Registration is unchanged. Worked example: p35, in an LSOA the
  mapping puts in SEL, is resident in NCL per PDS, so is NCL's current patient
  (`expected_current_patients`). `reference.lsoa_icb` is no longer read.
- R82: `sk_patient_id` is the same value in every source, under differing column names, so the
  conformed layer only renames it; PDS's practice and address histories conform directly into
  periods. The conformed-layer page lists the other sources to conform (PDS, SUS APC, ECDS, CSDS,
  MHSDS, deaths) and the proposed order.
- Where the conformed layer delivers (R81): beside OLIDS in `olids_final`, tables in `conformed` (read
  here) and secure views in `conformed_pseudo` for subscribers, allocated exactly as OLIDS (its
  publisher lookup today, the engine's derived-row allocation later). Pseudonymised only. New
  OQ82: publication-based allocation of data points, deferred in the requirements and now tracked;
  the conformed rows carry `publisher_organisation_code` to make it possible.
- Stage G2, as a decision (docs only, and the `olids` source's description; no definition, source SQL or engine change). The OLIDS schema
  (`NHSISL/LondonDataService.docs`) holds each code as the source system's concept and leaves
  mapping to SNOMED to the consumer, so a rename to OLIDS's names was not enough. R79: a conformed
  layer, its own project, maps OLIDS to SNOMED, applies the clinical date rule (R64, now amended: no
  `dp_clinical_date()` in dpengine) and the patient key (R65), drops deleted and test records, and
  later flattens the commissioning tables (R71); this repository reads it by `source()` only. R80:
  its `olids.observation` contract keeps the names the definitions read, so no frozen version
  changes. R65 corrected: `SK_PATIENT_ID` is on OLIDS `PATIENT`, not `PERSON`. New open questions:
  which concept map (OQ78), the key's column name (OQ79), confidential and spine-sensitive rows
  (OQ80), and OLIDS's own age columns and opt-out table for stage G3 (OQ81); OQ77 adds
  `SOURCE_EXTRACTION_DATE`. New page `docs/design/conformed-layer.md` (the project is `BillWoodNHS/lds.transform.conformed`); the WNL assessment's
  section 5 corrected; the `olids` source described as the conformed layer's schema.
- Homelessness no longer expires (R77, was OQ76): new `social.homeless.gp` version 2, released, and
  version 1 retired. Version 2 has no 365-day expiry; a housed record ends the period. Real codes from
  Pathway's suggested housing fields (R78): `social.homeless` version 2 (unstable housing or
  homeless) and the new `social.housed` (stable housing); the list's "other" and "unknown" codes
  neither start nor end homelessness. New status group `social.homeless` version 2 (terminal value
  `housed`). Worked example: p34, homeless from 10 Jan 2024, housed on 1 Sep 2025, homeless again
  from 1 Mar 2026 (`expected_status_resolution`; the synthetic records now carry real codes). The
  expiry examples in status-endings.md, the status resolution concept page and the definition
  reference no longer present homelessness as expiring. Engine tests that used version 1 as a
  released example now use version 2, or release their copy.
- Stage G1: WNL ICB's dbt models assessed (`docs/design/wnl-assessment.md`; every model in
  `docs/design/wnl-inventory.csv`, from `wnl-icb-analytics/dbt-analytics` at `e46c97e`). About 380
  phenotypes: 49 registers, 41 measurements, 35 medication groups and about 90 recorded events as
  statuses; about 150 NICE indicators and programme rules as constellations. Snapshots become
  history. Owner decisions:
  - R63: no date of birth, nor anything that reveals one (month and year, whole-year ages and
    age-band flags only).
  - R64: one rule for OLIDS clinical dates, in the engine until a cleaning layer exists.
  - R65: `sk_patient_id` from the OLIDS person record is the patient key.
  - R66: opt-outs apply by purpose of use; the type 1 opt-out is built as a status phenotype.
  - R67 to R70: ages as flags and bands only, from the GP date of birth or PDS's taken as
    mid-month; whole years in the PMI; a guard.
  - R71: the commissioning sources are the tables LDS emits.
  - R72: an age takes effect from the 1st of the month after the birthday, so no date of birth
    can be worked out (a warning in known gaps).
  - R73 to R75: age is an internal phenotype in a transient table with no retention, dropped at the
    start and end of each refresh; only allowed constellations read it; bands of any whole years
    or months.
  - R76: blood pressure as a fraction, with named PMI columns (paired measurements taken up).
  New open questions OQ76 (should homelessness expire?) and OQ77 (OLIDS load metadata). The
  synthetic OLIDS and commissioning names and `sk_patient_id` are listed as placeholders; the
  population on any date and a cleaning and modelling layer are future opportunities. Docs only: no
  engine or definition change.
- Stage F5: latest data points and the PMI built from them (R49 to R51). New generated models
  `dp_canonical_current_patients` (in the commissioner's sphere at the as-of date, and alive),
  `dp_canonical_latest` and `_uat` (each patient's latest data point per phenotype version, by type, in
  one shape: `contracts.yml` `latest`), and `dp_canonical_pmi_current` and `_uat`, now built only from
  the latest rows (a status column only while open); new secure views `dp_latest`, `dp_pmi` and their
  `_uat` (`macros/dp_latest.sql`), current patients only, with opt-outs, the use filter and the key
  remap. **Breaking for `pmi`:** any type but relational may be promoted, and `pmi.columns` takes
  `value`, `value_number`, `value_unit`, `value_kind`, `valid_from`, `valid_to` or a declared attribute,
  default `[value, valid_from]`; the status-only `status_value`, `presumed_start` and
  `clinically_first_dated` are gone (no definition used them). Promoted in the worked example:
  `qof.diabetes.register`, `qof.diabetes.gp`, `renal.ckd_register`, `clinical.body_weight` (v1 and the
  v2 attribute) and `urgent_care.ae_attendances_12m` v1 (`pmi` is outside the approval hash). Synthetic
  p26 is registered with a NEL practice, so death removes a current patient. New expected seeds
  `expected_current_patients`, `expected_latest_presented`, `expected_pmi_presented` and their tests;
  the opt-out test covers `dp_latest` and `dp_pmi`. Closes known gap 6. OQ68 (relational in the PMI),
  OQ69 (the latest shape's choices). In `dp_pmi` an accounting count is 0 (with its measure and unit)
  for a current patient with no period holding, as no period means zero; null only where the
  subscriber may not see the phenotype (owner's decision).
- Relationship cardinality (R59 to R62, the owner's decisions on OQ68 and OQ69). **Breaking:** a
  relational phenotype declares `meta.dp.relationship.cardinality` (`one_to_one`, `many_to_one`,
  `one_to_many`, `many_to_many`: sources to targets on any one date, per relationship type), outside
  the approval hash; `pds.registered_practice` is `many_to_one`. `generate` writes
  `tests/generated/test_<model>__cardinality.sql` for each side of one. A relational phenotype with
  one target per patient may be promoted to the PMI, showing the target while the relationship holds
  on the as-of date (the worked example promotes the registered practice). A measurement's latest
  `value` is its ratio as recorded, `numerator/denominator` (`dp_ratio_text`,
  `tests/test_ratio_text.sql`). `tests/test_no_patient_targets.sql` refuses patient targets until
  `target_entity_key` is remapped (known gap 25). OQ68 resolved; OQ69 keeps two choices.
- Stage F5, review fixes. Every latest order puts null dates last (Snowflake puts them first by
  default). A relationship starting after the as-of date is not the latest, and the PMI shows one only
  while it holds (started and not ended). A promoted relational phenotype must emit one relationship
  type (checked in its generated cardinality test), and that test treats an undated start as open
  (`dp_near()`). The default `pmi.columns` is `[value_number, valid_from]` for measurement and
  accounting; validate refuses a PMI column the type never fills. `dp_ratio_text` rounds fractions
  to six places and never casts a value beyond 1e15 to bigint.
- Stage F5, second review pass. `dp_pmi` works out which promoted phenotypes a subscriber may see in a
  CTE (Snowflake allows IN and EXISTS subqueries only in WHERE); the opt-out test likewise. A
  relationship with no start date is open (it may be the latest, and holds in the PMI), and one
  holding on the as-of date comes before a later one that has ended. A promoted constellation shows
  a result only while it holds. An undated death counts. The cardinality test compares null keys and
  relationship types null-safely. New `dp_canonical_current_patients_uat` (the death point's UAT
  stream version), read by `dp_latest_uat` and `dp_pmi_uat`. The contract describes the measurement
  `value`.
- Accounting at scale, second review pass. Patients with periods but no events left in the store
  (rows deleted from the source, the definition and store refreshed in full) are rebuilt and lose
  their periods; the store rule is inclusive, like the hook. Validation: the hook must be
  `col >= {{ dp_since() }}` with `col` giving `lds_first_seen`; an incremental definition may not roll
  up by `select distinct`, `qualify`, `having`, a window or `dp_lineage_json()` as well as `group by`;
  comments and string literals are ignored when finding the hook or a roll-up; no definition may
  `ref()` the engine's own models (`__steps`, `__events`, `__periods_build`). The agreement test runs
  only on `dev` and `pr`. `scripts/check-incremental.sh` gains build 5 (p2 deleted from the source).
  Rule 9 allows `cast(... as timestamp)` around `dbt.dateadd` for timestamps.
- Accounting at scale, review fixes. Incremental hook: the bound is inclusive
  (`where loaded_at >= {{ dp_since() }}`), so rows committed at the last load's instant are not
  missed; an incremental definition may not `group by` (a roll-up read incrementally replaced the
  stored day with its new records); the periods are rebuilt in `<model>__periods_build` with a marker
  row per rebuilt patient, and `<model>__periods` is a view without them, so a patient left with no
  periods (the as-of date moved back) loses its old ones; patients with store rows newer than the last
  periods build are rebuilt (a skipped or failed periods build no longer strands them); the as-of
  instant is kept per patient; the event store refuses a full refresh without its definition; the
  hook is found in any spelling. `make build` and `make build-sel` run with `--full-refresh`.
  Warehouse classes: no switch where `DP_WAREHOUSE_<CLASS>` is unset (the `LDS_DP_WH_*` defaults are
  gone) and none on the `pr` target. Rule 4 names `dp_since()` as its one exception. Worked example:
  four builds in `scripts/check-incremental.sh` and new synthetic attendances e19 to e22 (late rows for
  p6 and p25, a window closing for p2); the expected seeds gain their periods.
- Accounting at scale, step 3: the optional incremental hook. An accounting definition may declare
  `accounting.incremental: true` and read only rows loaded since its last build,
  `where loaded_at >= {{ dp_since() }}` (new `macros/dp_accounting_incremental.sql`; the flag and the
  hook are validated together, accounting only). dpengine generates `<model>__events` (incremental
  store of every event) and makes `<model>__periods` incremental: the periods are rebuilt only for
  patients with new or late rows, or whose window changes between the last build's as-of instant and
  this one's. Worked example `urgent_care.ae_attendances_12m` v2 (draft) and a late attendance (p5,
  dated 2025-12-20, loaded 2026-11-01; the expected seeds gain its periods). New `make
  build-incremental` (in `make ci` and the PR workflow): `scripts/check-incremental.sh` builds v2 twice
  and `tests/test_accounting_incremental_agrees.sql` compares it with v1 built in full. The DuckDB path
  reads `DP_DUCKDB_PATH` and the ECDS file the var `dp_ecds_attendances_csv` (dev only). Design note
  `docs/design/accounting-at-scale.md`; OQ67 (the hook's assumptions); known gap 24.
- Accounting at scale, step 2: warehouse size classes. A definition may declare `meta.dp.compute`
  (`xs`, `s`, `m`, `l`, `xl`, `2xl`); the models dpengine generates from it carry `meta.dp_compute`.
  New `macros/dp_compute.sql`: the platform's pre-hook on the definitions and generated folders
  (`dbt_project.yml`) switches to the class's warehouse on Snowflake (`DP_WAREHOUSE_<CLASS>`, default
  placeholder `LDS_DP_WH_<CLASS>`), the post-hook back to the target's; nothing on DuckDB. The class is
  outside the approval hash (no recorded hash changes), so `urgent_care.ae_attendances_12m` v1 takes
  `compute: s` as the worked example; `tests/test_compute_classes.sql` and
  `engine/tests/test_compute.py`. Not yet run on Snowflake (docs/known-gaps.md, item 23); OQ66 asks who
  may choose the large classes.
- Accounting at scale, step 1: the daily roll-up pattern. For high-volume sources an accounting
  definition emits one row per patient per day (`tally: sum`, the day's count in `event_amount`,
  `dp_lineage_json` for the day's records): the same periods from far fewer events
  (docs/authoring-guide.md). `dp_accounting_periods` takes an optional `events_sql` for tests; new
  `tests/test_accounting_daily_rollup.sql` checks the roll-up gives the worked example's periods.
- Stage F4 (**BREAKING**): accounting as periods (R53 to R56; docs/design/accounting-periods.md).
  An accounting definition now emits events (the envelope, then `event_at` timestamp and
  `event_amount` double: new `definition_types` in `contracts.yml`, `contracts.definition_columns()`)
  and declares `meta.dp.accounting` (`measure`, `window: {length, unit}` with unit minute to year,
  `tally: count | sum`, `tally_unit`; required for accounting, refused on other types). The engine
  generates `models/generated/accounting/<model>__periods.sql`, which calls the new macro
  `dp_accounting_periods`: an event counts from `event_at` up to, not including, `event_at` plus the
  window; the answer is computed at each change point up to the end of `dp_as_of_date`, equal
  neighbours merge, zero periods are dropped, the last is open. **The accounting contract changes:**
  `window_start` and `window_end` go; `window_length`, `window_unit`, `valid_from` and `valid_to`
  (timestamps) come. The visibility bound is the date of `valid_from`; `dp_present` closes a period
  still holding after the departure at midnight at the end of the departure date, with
  `departure_closed` true. The manifest check and constellation pins accept the periods model in
  place of the definition's own. **Hashes change:** `urgent_care.ae_attendances_12m` v1 and
  `nel.segmentation.diabetes_frequent_ae` v1 (now reading the open period) are rewritten in place
  under two amendments in `governance/amendments.yml`, a one-off exception agreed by the owner, in
  one pull request that mixes NEL and platform files (OQ65). Worked example: five synthetic ECDS
  attendances (a departure, a window that hands over to the next attendance, two on one day);
  `tests/test_accounting_periods_ae.sql` against `expected_ae_attendances_periods.csv`,
  `tests/test_accounting_presented_ae.sql` against `expected_ae_presented.csv` for NEL and SEL;
  engine tests in `engine/tests/test_accounting_periods.py`. Docs: the accounting settings and
  columns in `docs/reference/`, the authoring guide, README; open question OQ64 (period derivation,
  `event_amount` in every contract, period keys).
- Stage F3: attributes on status periods (R47) and a period's derivation from its starting assertion
  (R52; docs/design/phenotype-views.md section 4). Status phenotypes may declare attributes; each
  declares `take: start | end` (required, no default; refused on other types; a later version may
  not change it). `dp_status_periods` joins the assertions back to the steps that applied them,
  leaving the state machine as it is: `start` attributes and `derivation` from the assertion that
  opened the period, `end` attributes from the one that closed it (the new value's, or the terminal
  value's), null when expiry, death or `ended_by` closed it or it is open. **Resolved derivations
  change:** an assertion-mode period whose starting assertion is `inferred` is now `inferred`, not
  `observed`; pooled convergences stay `converged` (OQ62). `dp_present` applies the closure rules
  from the new generated macro `dp_status_attribute_rules()` (`macros/generated/dp_attribute_rules.sql`):
  in a period the subscriber's departure closed, `end` attributes are null; any date or timestamp
  attribute later than the departure is null; the per-type view rebuilds the packed `attributes`
  (new macro `dp_pack_values`), a phenotype's view each typed column. Permitted-values tests and the
  phenotype page (new Take column) cover status attributes. The approval hash covers `take`.
  Worked examples, both at `uat`: `renal.ckd_register.gp` v2 (`ckd_stage` and `recorded_on` take
  start, `resolution_code` takes end; a record with no clinical date is dated by its entry date and
  inferred) and `renal.ckd_stage.gp` v2 (`ending_code` takes end, through progression, regression,
  resolution and death). Three synthetic GP records: p1 (stage 4, no clinical date) and p3 (stage
  3a, entered after leaving NEL, then resolved). New tests `tests/test_status_attributes_ckd_register.sql`,
  `tests/test_status_attributes_ckd_stage.sql`, `tests/test_phenotype_view_ckd_register.sql`;
  `expected_status_resolution` and `expected_quality_flags` gain the new records' rows. New open
  questions OQ62 (pooled derivation) and OQ63 (periods learnt after a departure).
  Review fixes: `dpengine generate` reports a status attribute without `take` instead of failing
  with a KeyError; canonical status tables test `derivation` not null (it now comes from a join);
  the join back to the steps reads applied steps only; a second synthetic patient, p2, whose period
  ended before they left NEL but whose resolution was entered after, shows the date rule on a period
  the departure did not close, through a new timestamp attribute `ending_recorded_at` on
  `renal.ckd_stage.gp` v2 (new test `tests/test_phenotype_view_ckd_stage.sql`, seed
  `expected_ckd_stage_gp_view`); OQ63 now covers end evidence entered after a departure; the
  Snowflake check script gains Q3 (rebuilding attributes at departure); `docs/checks.md` lists the
  `take` rules.
  Second review: a generated test per assertion-mode version
  (`tests/generated/test_<model>__one_assertion_per_record.sql`) fails two assertions from one record,
  date and value that differ in derivation or attributes (the period would take its values by string
  order); the terminal lookup for `end` attributes skips assertions the steps ignored instead of
  repeating a platform rule; `expected_status_resolution` gains `definition_version`, so v1 and v2 of
  the CKD GP components are checked separately; the date rule is described as it is built (any period
  of a departed patient) in the authoring guide and presentation page; `ended_by` added to the
  design's `end` row.
- Stage F2: a view per phenotype (R48, R58; docs/design/phenotype-views.md). `dpengine generate`
  writes a secure view in `dp_phenotypes` (`dp_phenotypes_uat`, names ending `_uat`) for each
  visible phenotype whose version in that stream declares attributes or sets the new
  `present.own_view: true`. Each stream decides by the version it builds (R58): production follows
  the released version, UAT the latest UAT or released one, only that version. The views go through
  `dp_present` (new `phenotype` argument): entitlement, visibility bound, opt-outs, use filter and key
  remap as in the per-type views, the phenotype filter inside the view, and each attribute unpacked
  as a typed column at the end. `present` is presentation, not logic: it is not in the approval hash.
  Generated views no longer due are removed. Worked example: `dp_clinical_body_weight_uat` for NEL and
  SEL (`tests/test_phenotype_view_body_weight.sql`, `seeds/expected/expected_body_weight_view.csv`);
  two synthetic weights for p3, who moves from NEL to SEL, also add p3 to
  `gstt.diabetes.weight_recorded` (its expected results updated). New Snowflake check
  `scripts/snowflake-checks/phenotype_view_pushdown.sql` (OQ61), written, not run.
  Review fixes: the check script writes `create secure temporary view` (Snowflake's order);
  `validate` refuses a view name that clashes with another model or another id's view, a later
  version that drops an earlier version's view (no `own_view`, no attributes, or hidden), and
  `own_view` on a hidden phenotype; `generate` removes only files it wrote in `models/phenotypes/`
  and `validate` reports any other file there; the worked-example test finds its subscriber as the
  view does (`dp_current_subscriber()`); the whitespace hooks skip `models/phenotypes/`.
  Second review: the view checks now work from the views generate will write and the views
  committed. Names are unique across both streams (one id's production view cannot take another's
  UAT view name) and only written views are checked; a change that would remove a released id's
  committed production view is refused, also when `own_view` is switched off in place (drafts do
  not count, retiring the id is allowed); any hand-written file under `models/phenotypes/` is
  reported and `generate` will not overwrite it; the worked-example test drops a check that could
  not fail.
  Third review: `generate` itself refuses to delete a released id's production view, so running it
  before `validate` no longer gets round the rule; the Snowflake check compares the secure view with
  a plain view over the same table, reads bytes and partitions scanned from the session's query
  history, and says what to do if Snowflake hides them; a binary file under `models/phenotypes/` is
  reported rather than crashing; `models/definitions/CLAUDE.md` covers `attributes` and
  `present.own_view`.
- Stage F1: declared attributes (R45, R46, R48; docs/design/phenotype-views.md). A phenotype may
  declare extra columns in `meta.dp.attributes` (name, portable type, description, optional permitted
  `values`) and select them after its contract columns; `validate` checks names, types, the column
  list and that within an id attributes are only added, and refuses them on status phenotypes until
  F3 and on convergences. **Adds a column:** every canonical table and per-type presented view gains
  `attributes`, the declared attributes packed into one VARIANT (JSON on DuckDB; null when none),
  read with `dp_attr()`; canonical tables are written sorted by `data_point_id`, then `entity_key`.
  Generated tests check permitted values; the phenotype page and `export-record` list attributes.
  The freeze hash covers each attribute's name, type and values, not its description (no recorded
  hash changes: no phenotype had attributes). Rule 2 in `CLAUDE.md` and the principles say so.
  Worked example: `clinical.body_weight` v2 (uat) declares `is_converted_from_imperial`
  (`tests/test_attributes_round_trip.sql`, `seeds/expected/expected_body_weight_attributes.csv`).
  Review fixes: a malformed `attributes` block is a schema error, not a crash in `validate`; stale
  generated values tests are removed by `generate` and reported by `generate --check`; permitted
  values must be text (YAML `yes`/`no` keys are refused); new attributes go after the earlier
  version's, in order. `data_point_key` is documented as unique within a version, not across versions.
  Second review fixes: an earlier version's drop or retype no longer hides a later version's
  reorder (each pair of versions is checked on its own); attribute names that are reserved SQL words
  are refused; Snowflake packs with `object_construct_keep_null`, so a null attribute is a key on both
  platforms; values tests are generated only for attributes `validate` accepts; the phenotype page no
  longer mentions per-phenotype views (stage F2).
  Row identity (R57): `data_point_key` with `definition_version` identifies a row; no second key.
  Generated tests (`tests/generated/test_dp_canonical_*__key_unique.sql`) check the pair is unique in
  every canonical table and the key alone in production. `docs/lineage.md` says how a component key
  resolves through the reader's pinned version.
- Accounting windows may be minutes, hours, days, weeks, months or years (R56): the accounting
  design now uses timestamps and half-open periods (`docs/design/accounting-periods.md`, built in F4).
- Design adopted, not yet built (stage F): `docs/design/phenotype-views.md` (declared attributes
  packed into a VARIANT in canonical, per-phenotype views in `dp_phenotypes`, status period
  attributes from the starting or ending assertion, `dp_latest` for current patients, the PMI built
  from it) and `docs/design/accounting-periods.md` (accounting as rolling-window periods built from
  events). Decisions R45 to R55; OQ56 to OQ59 resolved, OQ60 deferred to after stage G. New
  `docs/future-opportunities.md` for ideas set aside.
  Review fixes: an accounting window is defined forwards from each event, so month windows agree with
  the change points at month ends; every status attribute declares `take`, and `end` attributes are
  null in a period closed by departure, also where the author writes the periods; `dp_latest` uses
  the build's as-of date; a PMI status column shows only an open period; known gaps 1 and 9 updated.
- Second review fixes on the docs review. The `can_reopen: false` reference now matches the engine:
  such a source may not start a period once the patient has history in the point, whoever ended it
  or if it expired. The README no longer says a convergence has its own canonical table. Fix: a
  subscription file whose `exclude` is a single id was split into characters, and one that is not
  valid YAML made `validate` crash; both are now named errors (`docs/checks.md` lists them).
  `test_docs.py` walks a recursive schema `$ref` once, and a stray backtick no longer hides the
  links after it from the link check.
- Review fixes on the docs review. `test_docs.py` follows `$ref` (the `ended_by`, `end_precedence` and
  `expiry` values were unchecked), requires each fixed value as a row in a table under its setting
  and each nested setting named in code (an example block no longer counts), and keeps underscores in
  code spans when working out GitHub anchors. The gaps it found are documented (`converge.ended_by`,
  `converge.end_precedence`, `converge.expiry` now have their own sections; status group
  `end_precedence`; `minimum_record` levels; `amendments.decided_by`). The status resolution flowchart
  now shows the group's rules comparing with the last applied value even after a period ends. The
  overview no longer says GSTT sees what SEL sees: it has its own opt-outs. Fix: a subscription file
  that is not a mapping made `validate` crash; it is now an error. "Current approval" becomes
  "recorded approval" in comments and docstrings (R44).
- Docs: emoji in headings, from a small key listed in `docs/README.md`; GitHub alerts (`NOTE`, `TIP`,
  `IMPORTANT`, `WARNING`, `CAUTION`), each used for its one purpose, in place of plain call-outs and
  the design documents' "superseded" banners; the root README explains each phenotype type with an
  example. Fix: the amendment diagram in `docs/concepts/change-control.md` did not render (a `;` ends
  a Mermaid statement). `engine/tests/test_docs.py` now rejects `;` in Mermaid blocks and alerts that
  GitHub would not render.
- Documentation review. New: `docs/README.md` (reading map by role), `docs/overview.md` (the system
  in plain English, patient p2 end to end), `docs/glossary.md` (with the words that mean more than
  one thing), concept pages in `docs/concepts/` (status resolution, convergence, presentation,
  assurance, change control) with Mermaid diagrams and worked examples from the seeds, an expanded
  `docs/lineage.md`, and a reference for every YAML setting and fixed value in `docs/reference/`
  (definition, status group, value set, governance files, columns). `engine/tests/test_docs.py`
  fails when a schema property, enum value, governance setting or contract column is undocumented,
  when a relative link or anchor in the docs is broken, or when a Mermaid block names no diagram type.
  The briefing is rewritten as v0.2 to match the decisions in force (R1 to R44; it said opt-outs were
  local only, and used `certified/` folders, `stage` and `--class`); requirements, architecture,
  status-endings and structure-and-value-sets carry dated "superseded in part" banners, their text
  unchanged. The authoring guide is task-led, with a type chooser and an assertion-mode example (its
  example used legacy status keys). `checks.md` splits out what `validate` checks and the freeze.
  Generated wording: the catalogue says "recorded approvals" (not "current", which R44 made wrong);
  a draft's phenotype page says its OLAF provenance is "draft" while a draft and gives the level of
  the body responsible. New OQ56 (resolved periods lose an author's `inferred` derivation); known
  gap: `derivation` and `result_kind` values are not checked.
- Fix: a subscription file could opt out on behalf of another subscriber (`subscriber:` naming
  another), bypassing the CODEOWNERS protection on that subscriber's own file. `validate` now
  requires `subscriber` to equal the file's name.
- Decision R44: an approval with a mismatched hash keeps counting, with a warning; OQ55 (should an
  unexplained mismatch fail CI on main?) to revisit after the re-hash. Documentation only.
- Stage E review fixes. The frozen-version check reads amendments at the base and requires
  `from_hash` to be the version's hash there, so an amendment must be merged before the change it
  allows. It fails closed: a base it cannot read is an error, unless the base is in an older
  definition format (`DEFINITION_FORMAT` in `engine/dpengine/freeze.py`, now 2), when it warns. The
  SQL hash keeps a comment that holds Jinja code (dbt still runs it), keeps spacing inside strings
  and reads a backslash-escaped quote. `dpengine new-version` sets the version on `meta.dp` only
  (not a citation's), keeps trailing comments, sets `definition_version` in any expression and
  checks the copy, deleting it if wrong. `validate` checks a per-value convergence's components and
  the death point at the versions used (pinned; released), and rejects `group_version` where no
  group file is followed. No expected result changed.
- **Breaking:** OLAF alignment, stage E: frozen versions (R41 to R43). A phenotype version that is
  released or has any approval is frozen: `dpengine scope --base` fails a change to its SQL (comments
  and spacing aside), settings, or the value set, status group or input versions it pins, names the
  readers, and replaces the pinned-value-set check. `dpengine new-version --id X` makes the draft
  next version. Status groups move to one file per version, `status_groups/<owner>/<id>/v<N>.yml`
  with `version:`; definitions pin `status.group_version` or `converge.group_version`; convergence
  components and `ended_by` entries are `{id, version, ...}`; a constellation's input versions come
  from its `ref()` names. The approval hash covers the pins. A hash mismatch now warns and the
  approval keeps counting (fixes the deadlock in code review issue 1); `dp_assurance.is_current` is
  renamed `is_as_approved` and `export-record` adds `is_amended`. New `governance/amendments.yml`
  (empty): an in-place fix to a frozen version, decided by LDS and agreed by every approving
  authority. Worked example: status group `lifestyle.smoking` v2 and draft `lifestyle.smoking.gp` v2.
  The six worked-example approvals warn until their authorities re-record them.
  `expected_quality_flags` gains `definition_version` and v2's flags; v1's results are unchanged.
  Fix: the `collapsed` status strategy reported the first date of a run of repeats as the open
  period's last evidence on the steps after it (`dp_status_steps.cur_last`); no period was affected.
- Plan for OLAF alignment stage E, frozen versions (`docs/design/olaf-alignment.md`): once approved
  or released, a version cannot change; status groups versioned and pinned like value sets (decided:
  option A); open questions OQ52 to OQ54. Plan only; no behaviour change.
- Code review fixes and simplifications. `governance/platform.yml` `provenance_owners` removed: the
  provenance of a phenotype or value set is checked only against its definition authority's kind
  (`definition_levels`), so any organisation may maintain a national or London definition by naming
  the body responsible (R28 reworded). Value sets gain optional `definition_authority` (the QOF
  clusters name `nhs_england`), and their owner must be an organisation. Messages and help say
  "partner organisation" where they said ICB. `dpengine approve` and `export-record` share one rule
  for the default version (`registry.pick_version`). `generate` and `validate` work out the approval
  state once per run (`validate.check_project`). New open question OQ51 (does the use filter compile
  on Snowflake?) with a check script, `scripts/snowflake-checks/use_filter_exists_in_or.sql`, kept
  valid on DuckDB by `engine/tests/test_snowflake_checks.py`. No expected result changed.
- **Breaking:** OLAF alignment, stage D: the minimum record. Every definition needs `name` and
  `purpose`; level 2 adds `intended_users`, `coverage` and `contact_role` (never an email); level 3
  adds `limitations`, `effective_from` and `review_by` (a warning once past), as
  `governance/platform.yml` `minimum_record` sets. Citations are not required yet (OQ43). New optional
  fields: `variant_of`, `licence` (default `default_licence`), `citations` (publisher, citation,
  version, `fidelity`, `modifications` unless as published, licence; values configured) and
  `definition_authority` (the organisation responsible for the definition, default the owner), whose
  kind must imply the phenotype's provenance (`definition_levels`). New organisation `nhs_england`,
  definition authority of the QOF and PDS phenotypes. A national phenotype with no
  national-fidelity citation warns: the SUS, CSDS and register QOF phenotypes do (OQ42). Descriptive
  fields left out of the approval hash, so every hash changed and the worked-example approvals were
  re-hashed. Registry gains `definition_authority` and `definition_name`; a generated page per
  phenotype in `docs/phenotypes/`, linked from the catalogue; `dpengine export-record` gives the
  record as JSON. The scaffolder writes `name` and `purpose` placeholders. No expected result
  changed.
- Provenance relabelled as "the level of the body responsible for the definition" (national,
  london, local) everywhere it is shown: the earlier "level at which the specification is adopted"
  was our interpretation, not OLAF's ("where the definition comes from"), and is withdrawn. OQ43
  rewritten as six questions for Jack. Labels only; no behaviour change.
- OLAF alignment, stage C3: presented views filtered by approved use, behind
  `filter_presented_by_use` in `governance/platform.yml` (off). A subscriber may list the uses its
  data sharing agreement permits (`uses` in `governance/subscribers.yml`; NEL lists
  `planning_and_analysis` as the worked example). New generated model `dp_use_filter`: per
  subscriber, the phenotype versions with a current approval for one of its uses, at the level the
  use needs, by an authority scoped to London or the subscriber. `dp_subscribers` gains
  `is_filtered_by_use`; `dp_present` applies the filter when it is true. Worked example with the
  filter forced on: NEL sees the four QOF diabetes phenotypes only. New open question OQ50 (who sets
  permitted uses). Expected results otherwise unchanged.
- **Breaking:** OLAF alignment, stage C2: partner organisations (R33 to R40). New
  `governance/organisations.yml` (id, kind, parent ICB, ODS/ONS/local codes as placeholders, team):
  any organisation may own phenotypes (`provenance_owners` `local: organisations`, dbt groups
  `org_<id>`, scope `owner:<org>`) and hold approving authorities, which now name their organisation
  and are scoped to London or an organisation. `governance/subscribers.yml` lists the organisations
  that receive data, with `commissioner_id` and a new `key_set`; GSTT subscribes with SEL's cut. A
  subscriber may opt out of any phenotype, shared ones included, and the opt-out hides only that
  phenotype's rows (reverses the briefing's settled rule 8, by the owner). Keys are remapped per key
  set, not per subscriber: every subscriber shares one set to begin with. `dp_subscribers` gains
  `key_set` and `organisation_kind`. Worked examples: a GSTT-owned constellation
  (`gstt.diabetes.weight_recorded`) with expected results, SEL opting out of `qof.diabetes.gp`, and
  dbt tests for opt-outs, key sets and GSTT's cut. Level 4 replication counts ICBs.
- Decisions R39 (one shared set of keys for every subscriber to begin with, each movable to its own
  later) and R40 (an opt-out hides only that phenotype's rows). R37 stands: the reversed opt-out rule
  was the owner's own.
- Decisions R34 to R38: organisations separate from subscribers; GSTT receives SEL's cut; an
  organisation's approval covers itself; any visible phenotype may be opted out of (reverses the
  briefing's settled rule 8); level 4 replication counts ICBs. Open questions OQ47 to OQ49. Stage C2
  work list (docs/design/olaf-alignment.md).
- Decision R33 (OQ46): owners and approving authorities go beyond ICBs to partner organisations such
  as providers; the list of partners will grow. Design follows.
- OLAF alignment, stage C (docs/design/olaf-alignment.md sections 5 and 6, R31, R32): assurance
  levels and approved use. Approving authorities in `governance/authorities.yml` (placeholders, none
  established); approvals in `governance/assurance/<authority>/<phenotype id>.yml`, each its own
  pull request (scope `approval:<authority>`) owned by the authority's team, written by the new
  `dpengine approve`. `validate` checks levels against the authority, levels 1 and 2 as exploratory
  only, level 4's replication and recommendation, and the weakest input for the same use and
  scope; an approval whose logic has changed (content hash) warns and stops counting. Approved uses
  and the minimum level to release (off) are in `governance/platform.yml`. New generated model
  `dp_assurance`; the catalogue gains an Assurance column. Worked examples: London CDG level 3 for
  the QOF diabetes phenotypes, peer review level 2 for A&E attendances and the NEL constellation.
  New open questions OQ44 (approver form), OQ45 (licence), OQ46 (provider organisations); OQ37
  resolved, OQ38 narrowed. Expected results unchanged.
- **Breaking:** OLAF alignment, stage B (docs/design/olaf-alignment.md, R28, R30). `meta.dp.class`
  becomes `provenance` (`national | london | local`: OLAF's level at which the specification is
  adopted) and `meta.dp.stage` becomes `lifecycle` (`draft | uat | released | retired`). Folders
  follow the owner: `models/definitions/lds/`, `<icb>/` (and the same under `seeds/value_sets/` and
  `status_groups/`). Value sets carry `provenance`; status groups lose `class`. QOF and PDS
  phenotypes are national. A `draft` is in no canonical union; a phenotype reads only inputs built
  where it is built, and nothing built may read a retired one (an error, was a warning). Which owner
  may hold which provenance is set in `governance/platform.yml` (`provenance_owners`). Registry
  columns `class`, `stage`, `is_active` become `provenance`, `olaf_provenance`, `lifecycle`,
  `is_released`, with `olaf_layer`; canonical and presented `definition_class` and
  `definition_stage` become `definition_provenance` and `definition_lifecycle`. Quorum keys, scope
  names (`owner:lds`, `owner:<icb>`) and the CODEOWNERS steward team drop "certified". `dpengine
  new-definition` loses `--class`, gains `--provenance` and writes a draft. Value set pins are
  checked by id, so moving files is not a change. Expected results unchanged.
- OLAF alignment, stage A (docs/design/olaf-alignment.md): the repository adopts the OneLondon
  Shared Analytics Framework's vocabulary. Definitions are **phenotypes**; rows stay data points;
  `constellation` keeps its name as a composite phenotype (R23). New glossary
  `docs/olaf-crosswalk.md`. `docs/catalogue.md` is now the catalogue of phenotypes, with an OLAF
  layer column worked out from the type. Decisions R23 to R27 (lifecycle states with `draft` below
  `uat`, QOF and PDS as national, a minimum level to release behind a setting that starts off,
  direct care not refused) and open questions OQ37 to OQ42. No schema or contract change.
- OLAF alignment plan: folders follow the owner, not the provenance (R28); published sources become
  `citations` with `fidelity` and `modifications` (R29); OQ43 asks Jack what OLAF provenance means.
  Stage B work list added; the minimum level to release moves to stage C, when levels exist.
- Status resolution as state machines (status-endings.md section 8.1): dpengine picks the cheapest
  strategy per point. `single_pass` (window functions, no recursion) for points with no transition
  rules, sources that may all reopen and no expiry from the start; `collapsed` (repeated values
  skip the recursion) where there is no `max_regression` or expiry; `recursive` otherwise. Each
  shortcut has a generated test, `tests/generated/test_*__agrees.sql`, that compares every row with
  the recursion (`dp_check_strategies` turns them off). Status groups are checked as state machines
  (one rule per transition, remaps consistent with the group's rules, a warning for values nothing
  can follow) and drawn in the generated `docs/status-groups.md`. New worked examples: smoking
  `p16` and a further APC spell for CKD `p22`.
- Status engine (R22, docs/design/status-endings.md): status groups in `status_groups/`; status
  definitions in `mode: assertions` emit evidence and dpengine generates their resolution
  (`macros/dp_resolve_status.sql`, models in `models/generated/status/`): same-day ties, transition
  rules (`remap`, `ignore`, `accept`), `max_regression`, terminal values, `ended_by` with
  `end_precedence`, per-point `expiry` from the start or the last evidence, and death from
  `governance/platform.yml`. New convergence rule `pooled` with ranked components, `can_reopen` and
  `start_from: highest_rank`. Rules that fire go to `dp_quality_flags`. Worked examples with
  expected results: smoking (S1 to S3), CKD stage and register (K1 to K4), `demographics.deceased`
  from five ranked sources, pregnancy (ended by outcomes, expiry from start) and homelessness
  (expiry from last evidence). New synthetic sources (placeholders): MHSDS, civil registration of
  deaths, PDS date of death, APC discharge and ECDS discharge status columns.
- **Breaking:** the status contract gains `has_quality_flags` (boolean, R20); every status
  definition adds the column (`false` for hand-written periods). The status scaffold now writes
  `mode: assertions`.
- Value sets (R21): interim value sets as seeds in `seeds/value_sets/`, read with
  `{{ dp_value_set('<id>') }}` at the version pinned in `meta.dp.terminology`, unioned by the
  generated `dp_value_sets` model (the shape agreed for the ontology project). The validator checks
  files, ownership and pins; `dpengine scope --base` rejects changes to pinned versions. The
  `reference.value_sets` source is gone. **Breaking:** `terminology` entries are now
  `{value_set, version}`.
- Guards: Jinja is rejected anywhere in partner YAML (dbt renders descriptions with `env_var` in
  scope).
- Structure (R19): local ids and folders gain a domain (`local/<icb>/<domain>/`), the NEL example
  becomes `nel.segmentation.diabetes_frequent_ae`; the validator checks folder, domain and owner
  against the id, `supersedes` (certified only) and warns on references to deprecated definitions;
  convergence SQL is generated into `models/generated/convergence/`; `dpengine generate` writes
  `docs/catalogue.md`; `dpengine scope` notes new domains. **Breaking for local definitions:** move
  them under a domain folder and rename their ids.
- Design proposals for decision: `docs/design/status-endings.md` (how statuses end, worked through
  smoking and CKD scenarios) and `docs/design/structure-and-value-sets.md` (ids, folders, domains,
  certification, interim value sets). Owner decisions recorded as R3 to R7 in
  `docs/open-questions.md`; new questions OQ21 to OQ30.
- Status endings: evidence-based model adopted (R8), local points may be ended by certified points
  (R9), sources ranked for same-day ties in convergence (R10); `can_reopen` and expiry kinds
  explained (sections 3.6 and 3.7).
- Status endings v0.2: decisions R11 to R16 (convergence rules, contested end date, same-source
  ties, `can_reopen`, per-point expiry, death as an early converged point); proposals for
  implausible evidence (section 3.8) and death (section 3.5).
- Status endings: implausible-evidence rules adopted (R17); death withdrawal by reading current
  state (R18); `has_quality_flags` proposed (OQ32).

## Unreleased
- Docs: design documents in `docs/design/` with the repo's differences listed; `docs/checks.md`,
  `docs/principles.md`, `docs/open-questions.md`, `docs/placeholders.md`.
- Claude Code context: `CLAUDE.md` at the root and in `models/definitions/`, `engine/`,
  `governance/`; `.claude/settings.json` with a hook that blocks edits to generated files and deny
  rules for Snowflake targets and key files.
- Tooling: pinned `requirements.txt`, `requirements-dev.txt`, `requirements-snowflake.txt`;
  `Makefile` shared by GitHub Actions and Azure DevOps; pre-commit with ruff, sqlfluff (dbt
  templater on DuckDB), yamllint and hygiene hooks; Dependabot; CodeQL; dependency review.
- Engine: guards on partner files (`dpengine validate`): file allowlist, forbidden Jinja, single
  select, reads only through `source()`/`ref()`/CTEs, definition YAML shape. New `dpengine scope`:
  one owner per change, CHANGELOG entry. Registry no longer crashes on YAML that is not a mapping.
  Coverage floor 80%.
- Tests: canonical tables now test `lineage_evidence` is not null and that `end_reason` never holds
  `departure_of_entity`.
- SQL in the worked examples brought to the lint rules (layout and aliasing only; results unchanged).
- `.user.yml` (dbt's per-machine id) removed from git and ignored.

## 0.1.0 (v0 scaffold)
- Engine: validation, generation, scaffolding.
- Contracts for five base types plus convergence (status).
- Worked examples: QOF diabetes (GP, SUS, CSS components; any_of, min_n, all_of convergence), body weight, A&E attendances, registered practice, NEL local constellation.
- Presentation layer: entitlement, visibility bound, departure closure, opt-outs, key remap (placeholder).
