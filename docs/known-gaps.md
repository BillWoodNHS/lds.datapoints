# Known gaps and choices made in v0

> [!NOTE]
> What has been verified, what has not, and the choices made without a decision. Open questions are
> in [open-questions.md](open-questions.md); placeholder values in [placeholders.md](placeholders.md).

## 🔍 Verified and not verified

> [!WARNING]
> Nothing here has run on Snowflake. Everything below that says "verified" means verified on
> DuckDB with synthetic data.

Verified on DuckDB with synthetic data: validation, generation, full `dbt build`, expected convergence results, departure closure, opt-outs, and status resolution (the smoking, CKD, death, pregnancy and expiry examples in `seeds/expected/expected_status_resolution.csv` and `expected_quality_flags.csv`).

NOT verified: anything on Snowflake (the declared attributes' `object_construct_keep_null` packing (null attributes kept as keys, as on DuckDB), `get(...)` reading and VARIANT sub-columns in canonical tables sorted by `data_point_id`, stage F1, assumed until F2's check script runs; `dp_present` rebuilding a status row's `attributes` at departure with `object_construct_keep_null` over `get(...)` values (`dp_pack_values`, stage F3; Q3 of `scripts/snowflake-checks/phenotype_view_pushdown.sql`); the recursive CTE in `dp_resolve_status_steps`, used only by points that need it, and its depth limit, MAX_RECURSIONS, which `tests/test_status_event_depth.sql` guards at 90 events per entity and point; profiles, secure views, `CURRENT_ACCOUNT()` lookup, `listagg`, date functions, contract type mapping, `dbt-snowflake` pin), the Azure DevOps pipelines and the GitHub workflows (written, not yet run on a hosted runner), the GitHub action versions.

Snowflake checks to run by hand, once an environment is named: `scripts/snowflake-checks/`. Each is
self-contained (inline data, no tables or grants) and says what result to expect.
`use_filter_exists_in_or.sql` asks whether the use filter in `macros/dp_present.sql` (a correlated
`exists` inside an `or`) compiles on Snowflake (OQ51); `engine/tests/test_snowflake_checks.py` keeps
it valid on DuckDB. `phenotype_view_pushdown.sql` asks whether a per-phenotype secure view prunes
the canonical table (against a plain view as the baseline, from the session's query history, since
Snowflake may hide a secure view's scan details), and whether VARIANT packing and reading match DuckDB (OQ61). It makes its own
synthetic data in temporary objects, so it needs a scratch schema; it is Snowflake-only and is not
run on DuckDB.

## 🚧 Not built

Not built: the `partner-quorum` check, the old-against-new `comparison-report`, a `lineage-check` of evidence-set structure, the least-privilege Snowflake build role, the PR sandbox on Snowflake (docs/open-questions.md OQ2).

## 🧱 Limits of what is built

Guards (`engine/dpengine/guards.py`) are lexical, not a SQL parser: they err towards rejecting, and they are defence in depth behind the build role, which does not exist yet.

Warning (R72): a phenotype that reads an age is deliberately inexact around the birthday: the age takes effect from the 1st of the month after it, so a date of birth cannot be worked out from the phenotype's dates. Users will want more exactness; any change needs IG approval. (Ages are not built yet; R73 to R75.)

When built (R73): the transient age table is dropped when a refresh ends and again when the next one starts. A run that is cancelled or killed skips the drop at its end, so the table stays, with birthday-derived data, until the next refresh starts.

Known rule breach: `pds.registered_practice` derives `lds_first_seen` from `start_date` because the PDS history has no load metadata (docs/open-questions.md OQ8).

## ❓ Choices made that need a decision

1. Visibility bound date per type (contracts.yml): status uses `presumed_start`, measurement `measured_at`, relational `start_date`, accounting the date of `valid_from`, constellation `valid_from`. A point is visible when that date is on or before the end of the patient's relationship to the commissioner. There is no start bound: a subscriber sees a patient's points from before they joined it.
2. Departure closure uses the LAST departure (maximum end date of the relationship), for status points only.
3. `lineage_evidence` is not exposed in presented views.
4. The key remap is a salted-hash placeholder (`dp_remap_key`), one key per key set (R39), not the production mapping table.
5. Convergence lineage lists every component period that overlaps an output period, including ones not needed to establish it.
6. Closed in stage F5: the PMI is presented per subscriber (`dp_pmi`), current patients only, built from the latest data points.
7. Research (SDE) account entitlement is not modelled.
8. Subscriber commissioner ids and account names are placeholders.
9. Accounting window anchor: decided (R53) and built in stage F4: rolling windows are stored as periods up to the end of `dp_as_of_date`. As-known reproducibility is still an open decision. Period derivation when the events differ is the engine's choice (`induced`), not yet agreed (OQ64).

## 🔁 Status resolution: choices to confirm

As built in v0 ([concepts/status-resolution.md](concepts/status-resolution.md), design record
[design/status-endings.md](design/status-endings.md)):

10. An `ended_by` point ends a status on the date the ender *starts* (each of its periods), not the
    day before. Contesting, progression and regression end the day before the new value (R12); death
    ends on the date of death. An ender that is an event (a pregnancy outcome) needs its own short
    expiry (the example uses the 42-day postnatal period) so that each event starts a new period.
11. On one date, an assertion is applied before an end event: a status that changes and ends on the
    same day is a one-day period. `end_precedence` decides between end events on the same date
    (terminal value, `ended_by`, death).
12. Transition rules compare an assertion with the last *applied* value, even after the period has
    ended. `max_regression` compares with the open period and its last evidence.
13. Data-quality flags: every listed transition rule (accept too), `max_regression`, the platform
    rules (no date, unknown value, after death, dated after load) and, only when a group says
    `unlisted: ignore`, unlisted transitions. Under `unlisted: accept`, unlisted transitions are
    ordinary changes and are not flagged. `can_reopen: false` refusals are not flagged.
14. `has_quality_flags` is true when an assertion behind the period was remapped, or an ignored
    assertion is dated within the period. Ignored assertions are not in the period's lineage; they
    are in `dp_quality_flags` with their record keys.
15. Same-day ties within a source use the later recorded date, then the group's value order (first
    listed wins).
16. A `can_reopen: false` source may change the value of an *open* period; it may not start one once
    the entity has history in the point (including after expiry).
17. Expiry ends on `anchor + days` (inclusive), when that date is before the next event or the
    as-of date. A still-open period whose expiry date is after the as-of date stays open.
18. Death applies only to points the engine resolves (`mode: assertions` and pooled convergences).
    Hand-written period definitions (the QOF diabetes examples) are not ended by death yet.
19. `dp_quality_flags` is a foundation table, not presented per subscriber yet (status-endings.md
    section 3.8 asks for the same entitlement as the data points).
20. The PMI still picks the latest open period per definition, not per status group.
21. Status resolution picks the cheapest of three strategies per point (`single_pass`, `collapsed`,
    `recursive`; status-endings.md section 8.1). The choice is proved equal to the recursion only on
    the synthetic examples, by the generated `tests/generated/test_*__agrees.sql`; the argument for
    why it holds in general is in section 8.1, not a formal proof.
22. `tests/test_status_event_depth.sql` still counts every event, so it is conservative for points
    that use `single_pass` (no recursion) or `collapsed` (one step per run of repeated values).
23. Warehouse size classes (`meta.dp.compute`) switch the warehouse with a pre-hook (`use warehouse`)
    and switch back with a post-hook (`macros/dp_compute.sql`). Not yet run on Snowflake: check that the
    hooks run in the model's session, that the build's role may use each warehouse, and that a failed
    model does not leave the session on the large warehouse for the next model on that thread (the
    post-hook does not run after a failure). There is no switch on the `pr` target or where a class's
    `DP_WAREHOUSE_*` is unset. Tests on DuckDB check only that classes resolve.
24. The incremental hook for accounting (`dp_since()`, design/accounting-at-scale.md) is checked on
    DuckDB only (`make build-incremental`). On Snowflake, check `delete+insert` on a composite key,
    `adapter.get_relation` for the store, `selected_resources` in the store's full-refresh guard, and
    that the source filter prunes micro-partitions. Each incremental build scans the store and the
    periods table to find the patients to rebuild. A row deleted from the source stays in the store
    until a full refresh (OQ67).
25. `target_entity_key` is not remapped at presentation, in `dp_relational` or `dp_latest`: a target
    that is a patient would reach subscribers as its core pseudonym. Until `dp_present` remaps it
    (with the subscriber's key set, as `entity_key`), `tests/test_no_patient_targets.sql` refuses any
    relational row whose `target_entity_type` is `patient` (R62).

## 🧊 Frozen versions and approvals

Frozen versions on a pull request that changes the definition format: `dpengine scope --base`
reads the base with the pull request's engine. When the format changes (stage E moved status groups
to one file per version; `DEFINITION_FORMAT` in `engine/dpengine/freeze.py` is raised), it cannot
read the base and warns "frozen versions not checked" instead of checking. Any other unreadable base
is an error. Review such a pull request's changes to released and approved versions by hand; on the stage
E pull request nothing but the format changed (the generated SQL of every released point is
unchanged; only the registry and the status steps gained the draft v2 rows).

Amendments: CODEOWNERS can require one team's review of `governance/amendments.yml` (the platform's),
not one per approving authority. `validate` checks that `agreed_by` names every authority that
approved the version (R42), but not that they actually agreed: the `decision_ref` is the evidence, and
the platform reviewer checks it.

A change to the hash itself (what `phenotype_parts` covers, or how `normalise_sql` reads SQL) is a
platform change that alters recorded hashes: approvals then warn until re-recorded, and an amendment
merged but not yet used stops matching and must be recorded again. The freeze is unaffected, because
it hashes the base and the pull request with the same engine.

Approval hashes from before stage E: the hash now covers the pins, so the six worked-example approvals
warn "content differs from what was approved" until each authority re-records them in its own pull
request. They still count (R44).

Approvals with a mismatched hash count (R44). If a real change of logic reached main despite the
freeze (on a pull request that changes the definition format, which only warns, or a push that skips
pull request checks), the catalogue and the use filter would show the old approval for the new logic
until someone acted on the warning. Branch protection on main is assumed, not checked here. OQ55
asks whether such a mismatch should fail CI on main.

## 🔓 Values not checked

- `derivation` and `result_kind` are free text to the build: neither `validate` nor the column
  contract checks their values against the lists in [reference/columns.md](reference/columns.md).
- A pooled convergence's periods are `converged`, whatever the derivation of the assertion that
  started them (R52 is built for assertion-mode points; OQ62).
