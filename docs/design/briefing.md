# lds.datapoints: Claude Code briefing (v0.1)

Dec 4, 2026

## Read this first

This briefing gives a Claude Code session the context to continue building `lds.datapoints`, a dbt framework that lets partner ICB analysts publish standardised data points on the London Data Service (LDS). The v0 scaffold exists and passes its checks on DuckDB; your job is to harden it and build on it, not to redesign it.

- **Intent lives in two design docs:** [Data Points: Requirements](requirements.md) and [Data Points: Architecture and delivery workflow](architecture.md), in this folder.
- **The repo is the source of truth for what is built.** Where the Architecture doc differs from the repo (listed below), follow the repo.
- **The owner is Bill Wood, Head of Data Engineering at LDS.** Ask him before changing a decision marked settled in this briefing.

## What Data Points is

Partner analysts write dbt models inside LDS's Snowflake account, via pull requests, that produce standardised **data points** about entities (patients) from OLIDS and commissioning datasets. LDS validates, builds and presents them to each subscriber ICB.

**Six types.** Each lands in its own canonical table.

| Type | What it is |
| --- | --- |
| status | A state of the entity over a period (presumed\_start to presumed\_end, null end = open) |
| measurement | A single measured value, original kept plus UCUM/SI standardised |
| relational | A dated relationship between two entities (patient to practice) |
| accounting | A tally over a window (A&E attendances in 12 months) |
| constellation | Different concepts combined (diabetes and 2+ A&E attendances) |
| convergence | The same concept combined across sources; lands in the converged type's table (status) with `derivation = converged` |

**Settled decisions (do not reopen without asking):**

- Convergence rules are `any_of` (default for registers), `all_of` and `min_n`. Components are ordinary per-source definitions with `role: component`, visible unless the author sets `visibility: hidden`.
- Time vocabulary: `clinically_first_dated`, `recorded_date`, `lds_first_seen` (from source load metadata, never build time), `presumed_start`, `presumed_end`. The bare phrase "first detected" is not used.
- Status end reasons: progression, regression, contested\_or\_countermanded, entity\_terminated, expiry, terminating\_clinical\_event, terminating\_non\_clinical\_event. `departure_of_entity` is presentation-only and per subscriber; it never appears in the canonical record.
- A subscriber's sphere is patients **registered with a practice OR resident in an LSOA** in its ICB, from dated PDS commissioning histories. Practice-to-ICB and LSOA-to-ICB use the **current** mappings, supplied by a separate process.
- A subscriber sees a patient's points up to the **maximum end date** of the patient's relationship to its commissioner. An ended diabetes point stays visible.
- The core pseudonym is stored and remapped per subscriber at presentation.
- Certified and local definitions both exist. A subscriber can opt out of another subscriber's **local** definition (subscriber-owned files in `governance/subscriptions/`); certified definitions cannot be excluded.
- Lineage is mandatory at record level, with evidence sets (outer array = alternatives, inner array = conjunction). No source-based filtering of converged points in v1.
- Full recompute first. No dynamic tables. Incremental builds later, using stable `data_point_key`.

## Repository map

Two halves: **contributors write definitions**; the **engine** (Python, `dpengine`) validates them and generates everything else; **dbt** builds it. The dev target is DuckDB with synthetic CSVs. Snowflake targets are untested placeholders.

| Path | Purpose | Edit by hand? |
| --- | --- | --- |
| `models/definitions/certified/<domain>/<id>/` | Certified definitions: SQL model plus `meta.dp` YAML | Yes (contributors) |
| `models/definitions/local/<icb>/<id>/` | One ICB's local definitions; dbt group `icb_<icb>` | Yes (that ICB) |
| `engine/dpengine/` | `contracts.yml`, `dp_meta.schema.json`, registry, validate, generate, scaffold, CLI | Yes (engine team) |
| `macros/dp_helpers.sql`, `dp_converge_status.sql`, `dp_present.sql`, `dp_schema.sql` | Key, lineage, interval merge, convergence, presentation, schema routing | Yes |
| `macros/generated/`, `models/generated/`, `models/canonical/`, convergence `.sql` files | Contracts, registry, subscribers, opt-outs, groups, canonical unions, PMI, convergence SQL | **No: run `dpengine generate`** |
| `models/foundation/dp_entitlement_timeline.sql` | Patient-in-commissioner periods from PDS histories | Yes |
| `models/presented/prod`, `uat` | Per-subscriber secure views, one line each calling `dp_present` | Rarely |
| `governance/` | `subscribers.yml`, `quorum.yml`, `subscriptions/<icb>.yml` | Yes (owner teams) |
| `sources/sources.yml`, `data/synthetic/` | Sources; on DuckDB each is a CSV via `external_location` | Yes |
| `seeds/expected/`, `tests/` | Expected results and singular tests | Yes |
| `azure-pipelines/`, `.github/` | ADO pipelines (first home), Actions PR checks, CODEOWNERS | Yes |

**Build flow:** definitions (`dp_work`) feed canonical tables per type (`dp_canonical`, plus a `_uat` stream), which feed presented views (`dp_presented`). Contributors never depend on the presentation layer. Two streams: `prod_stream` builds stages `local` and `certified`; `uat_stream` also builds `uat`.

**Where the repo differs from the Architecture doc:** one model per definition version (`meta.dp.version`, `meta.dp.stage`) rather than a `versions:` list; deployment pipelines start in Azure DevOps (GitHub Actions later); GitHub Actions runs only Snowflake-free PR checks on DuckDB.

## Commands and definition of done

Setup (use a virtualenv):

```bash
pip install -e "engine[dev]" dbt-core dbt-duckdb
```

| Command | What it does |
| --- | --- |
| `dpengine validate` | Schema, contract, naming, path, owner, lifecycle and governance checks |
| `dpengine validate --manifest target/manifest.json` | Also compares declared `sources` and `inputs` to what the SQL uses (run after a dbt build) |
| `dpengine generate` / `generate --check` | Write generated files / fail if committed output is stale |
| `dpengine new-definition --type <t> --class <local\|certified> --owner <o> --id <dotted.id>` | Scaffold a contract-conformant definition |
| `dbt build --profiles-dir .` | Build and test on DuckDB (subscriber `nel` by default) |
| `dbt build --profiles-dir . --vars '{dp_subscriber: sel}'` | Same, presented as another subscriber |
| `pytest engine/tests -q` | Engine tests |

**A change is done when all of these pass:** `pytest engine/tests`, `dpengine generate --check`, `dpengine validate --manifest target/manifest.json`, and `dbt build` for both `nel` and `sel`. At the v0 baseline `dbt build` passes 58 of 58 and pytest passes 10 of 10.

**Habits that save time**

- After editing a definition YAML, run `dpengine generate` before `dbt build`, because convergence SQL and canonical unions are generated from it.
- Add or update a worked example and its expected-results seed with every behaviour change. The expected results are the specification.
- Commit messages: short, imperative. Do not commit `target/`, `logs/` or credentials.

## Rules that must not be broken

1. **Never hand-edit generated files.** Change the definitions, governance files or the engine, then run `dpengine generate`. CI fails on stale output.
2. **Column contracts are law.** Every definition model produces exactly the columns, order and types in `engine/dpengine/contracts.yml`, enforced by dbt model contracts. A convergence produces the status contract.
3. **Naming:** model name is the id with dots as underscores, plus `_vN` for version above 1. One active version (stage `local` or `certified`) per id.
4. **Sources and refs:** contributing datasets use `source()`; data point models may `ref()` each other; constellations list every `ref()`d definition in `meta.dp.inputs`.
5. **Lineage on every row.** Aggregated rows use `dp_lineage_json()`; row-level definitions build the JSON inline. Converged and constellation rows reference component point keys.
6. **`lds_first_seen` comes from source load metadata**, never from `current_timestamp` or build time.
7. **No `departure_of_entity` in canonical data.** It is applied only in `dp_present`, per subscriber.
8. **Opt-outs apply to local definitions only**, and are owned by the subscriber who opts out. The validator and a dbt test both check this.
9. **Portable SQL.** Everything must run on DuckDB and Snowflake. Wrap `dbt.dateadd` results in `cast(... as date)` (DuckDB returns timestamps, which breaks contracts). Prefer `dbt.listagg`.
10. **Untrusted SQL.** Contributors' SQL runs in LDS's account. Do not widen what PR checks can access: no secrets in PR workflows, `pull_request` not `pull_request_target`, no file changes outside the contributor's allowed folders.
11. **Public repo.** Use only synthetic data, placeholder ids and placeholder account names. Never commit credentials or real patient-level data.

## Worked example and expected results

The QOF diabetes example exercises every part of the design on synthetic patients p1 to p7. Treat the seeds in `seeds/expected/` as the specification.

| Definition | Type | Source | Rule |
| --- | --- | --- | --- |
| `qof.diabetes.gp` | status, component | `olids.observation` | Diagnosis code starts a period; next resolved code ends it (regression) |
| `qof.diabetes.sus` | status, component | `sus.apc_spells` | First spell with ICD-10 E10 to E14; open |
| `qof.diabetes.css` | status, component | `css.contacts` | First coded contact; open |
| `qof.diabetes.register` | convergence, `any_of`, stage certified | the three components | Union of periods |
| `qof.diabetes.register_min2` | convergence, `min_n` (n=2), stage uat | the three components | Needs two sources at once |
| `qof.diabetes.register_all` | convergence, `all_of`, stage uat | the three components | Needs all three at once |
| `clinical.body_weight` | measurement | `olids.observation` | Originals kept; lb converted to kg |
| `urgent_care.ae_attendances_12m` | accounting | `ecds.attendances` | Count in the 12 months to `dp_as_of_date` |
| `pds.registered_practice` | relational | `pds.patient_practice_history` | Dated patient-to-practice history |
| `nel.diabetes_frequent_ae` | constellation, **local** (NEL) | register plus A&E tally | Open register status and 2+ attendances |

**What a correct build produces**

- `any_of` register: p1 from 2018-03-01 (open); p2 from 2019-01-15 (open); p3 from 2022-09-09; p5 from 2023-02-01; p6 two periods, 2015-01-01 to 2017-06-30 (regression) and 2021-04-01 (open); p7 from 2021-05-01.
- `min_n` 2: p1 from 2020-06-10; p2 from 2019-02-20. `all_of`: p2 from 2021-05-05.
- Entitlement: p2 and p3 leave NEL (to SEL) on 2022-12-31 and 2023-06-30; p7 was only ever SEL.
- Presented to **nel**: p2 and p3 are closed at those dates with `end_reason = departure_of_entity` and `departure_closed = true`; p7 is not visible.
- Presented to **sel**: all open (p2, p3 and p7 visible), and `nel.diabetes_frequent_ae` is hidden by SEL's opt-out file.
- The constellation returns p1 and p5 (open diabetes, 3 and 2 A&E attendances in the window).

## Known gaps and open decisions

**Not verified.** Everything runs only on DuckDB with synthetic data. Untested: the Snowflake profiles, secure views, the `CURRENT_ACCOUNT()` subscriber lookup, `listagg` and date functions on Snowflake, contract type mapping, and both pipeline sets. The custom `partner-quorum` check is not built.

**Choices made in v0 that the owner must confirm** (full list in `docs/known-gaps.md`):

- Visibility bound date per type: status `presumed_start`, measurement `measured_at`, relational `start_date`, accounting `window_end`, constellation `valid_from`.
- Departure closure uses the last departure and applies to status points only.
- `lineage_evidence` is not exposed in presented views.
- The per-subscriber key remap is a salted-hash placeholder (`dp_remap_key`).
- Convergence lineage lists every overlapping component period, including ones not needed to establish the point.
- There is no per-subscriber PMI overlay, and research (SDE) account entitlement is not modelled. A research entitlement must relate to an ICB or practices within it.
- Commissioner ids and Snowflake account names in `governance/subscribers.yml` are placeholders.

**Open decisions from the design docs:** whether local-only changes need a UAT gate; PMI promotion approval; the accounting window anchor; as-known reproducibility; who certifies; the IG rule for derived points; compute cost attribution; sample data for partners' development target.

**IG decision deferred:** whether evidence from a publication-based allocation should restrict visibility of converged points. v1 applies no source-based filtering.

## Suggested next work, in order

1. **Add a `CLAUDE.md`** at the repo root summarising sections 3 to 5 of this briefing (repo map, commands, rules), and a `LICENSE`. Copy the two design docs into `docs/design/` as markdown.
2. **Fix the Architecture doc differences** listed under the repository map, so the docs and repo agree.
3. **Make the checks required:** turn on the `pr-checks` workflow as a required status check, with secret scanning, push protection and Dependabot.
4. **Snowflake spike.** Create a scratch database, run `dbt build --target pr`, and fix what breaks: contract type mapping, `listagg`, `dateadd`, the secure views and the `CURRENT_ACCOUNT()` lookup in `dp_present`. Record the results in `docs/known-gaps.md`.
5. **Build the `partner-quorum` check** (reads `governance/quorum.yml`, fails until each required team has approved) and document the GitHub ruleset and merge queue.
6. **Replace placeholders:** the real key-remap mapping table, commissioner ids and account names, with owner sign-off.
7. **Pilot with real QOF definitions** (diabetes first, then the other QOF conditions and levels) alongside one lead ICB analyst. Add an A&E frequent-attender accounting definition.
8. **Build the old-versus-new comparison report** required when an existing certified rule changes, and wire it into the PR template and CI.
9. **Incremental builds** using stable `data_point_key`, once full recompute cost is measured on real data volumes.

When you finish a step, update `CHANGELOG.md` and `docs/known-gaps.md`, and tell the owner which decisions in this briefing the work touched.
