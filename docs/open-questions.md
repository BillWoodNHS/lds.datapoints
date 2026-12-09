# Open questions

The single list of decisions still to be made, and of scenarios not handled yet. Each item says
where it came from and what happens today, so nothing is silently assumed. When an item is decided
or built, move it to "Resolved" with the outcome and the date. Placeholder *values* (names, ids,
thresholds) are in [placeholders.md](placeholders.md); v0 behaviour choices awaiting confirmation
are in [known-gaps.md](known-gaps.md).

## Decisions needed

| ID | Question | Current behaviour | Source |
| --- | --- | --- | --- |
| OQ1 | **Hosting:** which GitHub organisation owns the repository, and does it stay public? | Personal account, public, `main` unprotected. Proposed: the OneLondon organisation (NHSISL); private or internal once real account names or real definitions arrive, unless they are kept out of the repo | setup review, Dec 2026 |
| OQ2 | **PR sandbox on Snowflake:** run on every pull request, or only after an LDS reviewer approves? | No Snowflake job in PR checks. Proposed: behind an environment that needs an LDS reviewer, with a sample-only role, because branch workflows can read the credentials they are given | architecture section 8 |
| OQ3 | **Team names and membership** (engineering, certification board, clinical reviewers, IG, one per ICB). | Placeholders `lds-datapoints-*` in CODEOWNERS, not connected. Design docs use `dp-*` | architecture section 6 |
| OQ4 | **`partner-quorum`:** custom check, or ruleset required reviewers if the plan offers them? | Not built. Certified changes need manual checking | architecture decision 3 |
| OQ5 | **Sample data for partners' own `dev` target.** | DuckDB with `data/synthetic/` only | architecture decision 4 |
| OQ6 | Does the all-partner UAT gate apply to local-only definitions? | Proposed: PR review always; all-partner gate for certified and shared infrastructure | requirements decision 1 |
| OQ7 | Who approves promotion to the PMI, and is it certified-only? | Any definition with `pmi.promote` contributes | requirements decision 2 |
| OQ8 | **`lds_first_seen` for `pds.registered_practice`.** The PDS practice history has no load metadata, so the definition uses `start_date`, which breaks the rule that it comes from source loading. | `cast(start_date as timestamp)`. Needs a load timestamp on the PDS source (lds.data-ingestion) | setup review, Dec 2026 |
| OQ9 | Accounting window anchor: rolling at build date, or fixed snapshots? | Rolling, anchored on `var('dp_as_of_date')` | requirements decision 3 |
| OQ10 | Must past reports be reproducible as known at a date? | No; every row carries the release | requirements decision 4 |
| OQ11 | Who certifies at London level, and who sits on the certification board and clinical reviewers? | Not decided | requirements decision 5, architecture decision 7 |
| OQ12 | IG rule for derived points from sources a subscriber is not entitled to. | No source-based filtering in v1 | requirements decision 6 |
| OQ13 | Compute cost attribution for partner-authored models. | Not decided | requirements decision 7 |
| OQ14 | Notice period before a retired phenotype stops building. | Not implemented: `retired` stops building at once, and is refused while anything built reads it | architecture decision 6 |
| OQ15 | Long-term home of deployment: Azure DevOps or GitHub Actions? | ADO for UAT and production; GitHub Actions for PR checks | architecture decision 2 |
| OQ16 | **One CHANGELOG for many partners.** Every PR edits `CHANGELOG.md`, which will conflict in the merge queue. Move to one file per change (fragments) collected at release? | `dpengine scope --require-changelog` requires an edit to `CHANGELOG.md` | setup review, Dec 2026 |
| OQ17 | **Where environment-specific names live.** `lds.core.engine` keeps them only in `environments/<env>.yml`; here they are in `profiles.yml` (env-var defaults) and `governance/subscribers.yml` (accounts). | Placeholders in both files | setup review, Dec 2026 |
| OQ18 | **Supply chain:** pin GitHub Actions to commit SHAs, and lock transitive Python dependencies (pip-tools or uv)? | Actions by major tag, top-level Python pins; Dependabot for both | setup review, Dec 2026 |
| OQ19 | Enforce the branch convention `dp/<owner>/<name>`? | Documented, not checked | architecture section 5 |
| OQ20 | SQL lint renders on DuckDB. Also lint the Snowflake rendering once `dbt-snowflake` compiles without an account? | DuckDB only | setup review, Dec 2026 |
| OQ28 | Value sets in a public repository: SNOMED CT and dm+d licensing (codes only, or descriptions too), and files over 500 KB. | Proposed: codes only; large sets wait for the ontology project | structure-and-value-sets.md |
| OQ29 | Interface with the ontology dbt project (Guy's and St Thomas' AI centre): columns, id format, versioning. | Proposed shape: `value_set_id, value_set_version, code_system, code` | structure-and-value-sets.md |
| OQ33 | Latency of the PDS date of death in the weekly commissioning PDS refresh, and of the civil registration. | Unknown; measure in the death pilot | owner, Dec 2026 |
| OQ34 | Presenting `dp_quality_flags` per subscriber: same entitlement as the data points, and which columns (record keys)? | Foundation table only (known-gaps.md, item 19) | status-endings.md, section 3.8 |
| OQ35 | Move the QOF diabetes examples to assertion mode and a `pooled` register (status-endings.md, section 6), changing their expected results? | Hand-written periods; `any_of`, `all_of`, `min_n` as before | status engine build, Dec 2026 |
| OQ36 | Confirm the v0 status-resolution choices in known-gaps.md, items 10 to 18 (end dates, same-day order, flags, `can_reopen`, expiry). | Built as described there | status engine build, Dec 2026 |
| OQ38 | **Level 4 authority and licensing:** which body certifies at level 4 (placeholder `onelondon`, on `london_cdg`'s recommendation), whether the London CDG approves at level 3 across London (presumed, R32), and which licence the phenotype records carry. | `onelondon` placeholder; every authority `established: false` (governance/authorities.yml) | OLAF alignment, Dec 2026 |
| OQ39 | Is `case_finding` a fourth approved use, or part of direct care (or planning and analysis)? | Uses held as configuration; OLAF's three to begin with | OLAF alignment, Dec 2026 |
| OQ40 | Minimum assurance level to release, per provenance. | Setting off (R26); proposed national 2, london 2, local 1 | OLAF alignment, Dec 2026 |
| OQ41 | The quorum (`governance/quorum.yml`) becomes consent to release on the shared platform, not clinical assurance. This narrows a decision the briefing marks as settled. | Proposed; quorum rules unchanged until agreed | OLAF alignment, Dec 2026 |
| OQ42 | Are the QOF diabetes phenotypes that read SUS and CSDS (`qof.diabetes.sus`, `.css` and the registers that combine them) national, like the GP rule, or london? | All national (R25) unless decided otherwise. Stage D's placeholder citations mark them `adapted` (QOF reads GP records only), so `validate` warns that each is national without a national-fidelity citation: if adapting makes them LDS's, they become london with `definition_authority: lds` | OLAF alignment, Dec 2026 |
| OQ43 | **For Jack (OLAF), on provenance.** (1) OLAF defines provenance as "where the definition comes from" (national, London, local, draft). Is it the level of the body **responsible for the definition**: nationally prescribed, defined across London, or defined by one organisation? (2) If a local organisation adapts a national specification (for example a different lookback), is it then local? (3) Is recording "draft" as a lifecycle state rather than a provenance value acceptable, since it describes maturity, not origin? (4) Does "local" cover a provider (for example GSTT) as well as an ICB? (5) Would OLAF record the responsible body itself (`definition_authority`, for example NHS England) and the published sources as `citations` with fidelity and modifications in the minimum record, and should level 3 and above require a citation? (6) If (1) is yes, would OLAF consider a name that says so ("definition authority"), since "provenance" reads as origin in plain English? | Read as (1) yes, (2) yes; draft is a lifecycle state (R24); local includes providers (R34); `provenance` kept as the name, labelled "the level of the body responsible for the definition"; `definition_authority` and `citations` built in stage D, the level checked against the body (design/olaf-alignment.md, sections 3 and 7) | OLAF alignment, Dec 2026 |
| OQ44 | **A form for approvers:** non-technical approvers need a way to record an approval without an IDE or editing YAML (for example a web form that opens the pull request `dpengine approve` would write). | Not built; approvers delegate entry to a technical user, named in `recorded_by` (R31) | OLAF alignment, Dec 2026 |
| OQ45 | **The repository's licence:** it is AGPL-3.0. Is that right for phenotype definitions shared across London and with OLAF, or should definitions and records carry a separate licence (for example OGL or CC BY)? Needs IG or legal review. | AGPL-3.0 for everything | OLAF alignment, Dec 2026 |
| OQ47 | **Organisation codes:** does every organisation carry an external code, and from which assigning authority (ODS, ONS, or a local code assigned by LDS)? | Proposed: required, a list of `{system: ods \| ons \| local, code}`, ODS where one exists; the short `id` stays the key for folders and ids (design/olaf-alignment.md, stage C2) | OLAF alignment, Dec 2026 |
| OQ50 | **Who sets a subscriber's permitted uses,** and when is the use filter switched on? Proposed: LDS sets `uses` in `governance/subscribers.yml` from each subscriber's data sharing agreement (a platform file); a subscriber narrows further with opt-outs. Which uses each subscriber's agreement permits needs confirming. | `uses` in subscribers.yml; NEL `planning_and_analysis` as a placeholder; `filter_presented_by_use` off | Stage C3, Dec 2026 |
| OQ51 | **Does the use filter compile on Snowflake?** `macros/dp_present.sql` keeps a row when the subscriber is not filtered, or when `dp_use_filter` has a match: a correlated `exists` inside an `or`. DuckDB accepts it; Snowflake has rejected that kind of subquery before. It builds every presented view. | Unverified. Run `scripts/snowflake-checks/use_filter_exists_in_or.sql` in any Snowflake worksheet: if its first query fails and the second runs, switch `dp_present` to the left join | Code review, Dec 2026 |

## Resolved

| ID | Decision | Date |
| --- | --- | --- |
| R1 | `dpengine` stays in this repository for now. It does not go into `lds.core.engine`; it may become its own engine repository later. | 2026-12-04 |
| R2 | GitHub team names are left unconnected to begin with; CODEOWNERS keeps placeholder team names. | 2026-12-04 |
| R3 | End-reason precedence varies per data point, held in YAML with the data points that countermand, regress or progress it. | 2026-12-04 |
| R4 | Certified points can be ended only by certified points. (Whether local points may be ended by certified points: OQ21, proposed yes.) | 2026-12-04 |
| R5 | A definition does not keep its id when it is certified. | 2026-12-04 |
| R6 | Domains are not a fixed list. | 2026-12-04 |
| R7 | Value sets are both certified and local. They become a source from a separate ontology dbt project; until then an interim, replaceable approach is used (OQ29). | 2026-12-04 |
| R8 | Status endings use the evidence-based model: definitions supply evidence, the engine builds periods and applies contesting, progression, regression, expiry and death (design/status-endings.md). | 2026-12-04 |
| R9 | Local points may be ended by certified points, provided it works in the build. | 2026-12-04 |
| R10 | In a convergence, contributing sources are ranked; on a same-day conflict the higher-ranked source wins. | 2026-12-04 |
| R11 | Convergence rules: `pooled` (pool evidence, then contest), `any_of`, `all_of`, `min_n` (contest within each source, then combine). | 2026-12-04 |
| R12 | A contested, progressed or regressed period ends, by default, the day before the new status starts. | 2026-12-04 |
| R13 | Same-day conflicting evidence within one source: the later recorded date wins, then the status group's value order. | 2026-12-04 |
| R14 | Each source in a convergence has a `can_reopen` setting. | 2026-12-04 |
| R15 | Each data point sets its own expiry and whether the clock runs from the start or from the last evidence. | 2026-12-04 |
| R16 | A certified death point is not a production prerequisite, but is an early implementation of the pattern, converging civil registration, GP, A&E and admitted care data. | 2026-12-04 |
| R17 | Implausible evidence uses declared `remap`, `ignore` and `accept` rules (per status group, plus platform-wide rules), and every rule flags into a data-quality table. | 2026-12-04 |
| R18 | Death: PDS date of death (weekly commissioning refresh) is a source, ranked second. Wrong death records withdraw themselves: PDS and civil registration are full reloads and GP corrects the same record, so components read current state only: the ingestion `latest` model, leaving out records marked `__is_deleted`. | 2026-12-04 |
| R19 | Structure (was OQ30): certified ids `<domain>.<name>`, local ids `<icb>.<domain>.<name>`, folders matching, open domains with a generated catalogue, certification as a new definition with `supersedes`, convergence SQL generated outside definition folders. | 2026-12-04 |
| R20 | The status contract gains a yes/no `has_quality_flags` column (was OQ32). | 2026-12-04 |
| R21 | Interim value sets: seeds in `seeds/value_sets/` behind `dp_value_set()` and the generated `dp_value_sets` model; pinned versions are immutable (proposal decision 4, accepted with "go ahead"). | 2026-12-04 |
| R22 | Status engine built (was OQ27 for death): status groups, assertion mode, `ended_by`, `end_precedence`, per-point expiry, `pooled` convergence with rank and `can_reopen`, implausible-evidence rules with `dp_quality_flags`, and `demographics.deceased` applied platform-wide, with smoking, CKD, death, pregnancy and expiry worked examples. | 2026-12-04 |
| R23 | Adopt OLAF's vocabulary (design/olaf-alignment.md): definitions are phenotypes, rows stay data points, and the `constellation` type keeps its name as a composite phenotype. | 2026-12-08 |
| R24 | Lifecycle states `draft`, `uat`, `released`, `retired`, with `draft` below `uat`. OLAF's draft provenance is the `draft` state. | 2026-12-08 |
| R25 | QOF and PDS phenotypes have national provenance, owned by LDS. | 2026-12-08 |
| R26 | A minimum assurance level to release, behind a setting that starts off. | 2026-12-08 |
| R27 | The engine does not refuse direct care as an approved use. | 2026-12-08 |
| R28 | Phenotype, value set and status group folders follow the owner (`lds/`, `<icb>/`), not the provenance. `provenance` keeps OLAF's name and values, labelled as the level of the body responsible for the definition (the earlier wording, "the level at which the specification is adopted", was our interpretation and is withdrawn, 2026-12-09); the provenance must match the definition authority's kind (`definition_levels`, configuration), which replaced the owner-based `provenance_owners` (code review, 2026-12-09), so any organisation may maintain a national or London definition. | 2026-12-08 |
| R29 | Published sources are recorded as `citations`, each with `fidelity` (`as_published`, `equivalent`, `adapted`, `inspired_by`) and free-text `modifications`, required unless as published. Proposed to OLAF through OQ43. | 2026-12-08 |
| R30 | Stage B of the OLAF alignment built without a migration command or backwards compatibility (nothing is in production until the owner says so). Status groups lose `class`; value sets carry `provenance` (QOF ones national); a draft is in no canonical union; `demographics.deceased.pds` is london; "certified" names go (quorum keys, the CODEOWNERS steward team). | 2026-12-08 |
| R31 | Assurance records (OQ37, option A′): one folder per approving authority, `governance/assurance/<authority>/<phenotype id>.yml`, owned in CODEOWNERS by its team; an approval is its own pull request. Approvers may delegate entering a record to a technical user, named in `recorded_by`; a form for non-technical approvers comes later (OQ44). | 2026-12-09 |
| R32 | Approving authorities (OQ38, in part): level 2 is peer review within the owner's own group (an ICB peer reviews its own phenotypes; an organisation such as GSTT approving within itself is level 2); an ICB's CDG approves at level 3 for that ICB; the London CDG approves at level 3 across London (presumed until Jack confirms); level 4 has a placeholder authority. | 2026-12-09 |
| R33 | Owners and approving authorities go beyond ICBs (OQ46): partner organisations such as providers can own phenotypes and approve within their own scope, and the list of partners will grow. How (organisations as a list separate from subscribers, provider scopes, entitlement) is the next stage's design. | 2026-12-09 |
| R34 | Partner organisations are a list of their own, separate from subscribers: an organisation can own phenotypes and hold approving authorities without receiving data. | 2026-12-09 |
| R35 | Only ICBs receive data, with one exception: GSTT receives the same cut as SEL ICB (the same entitlement, under its own subscription and opt-outs). | 2026-12-09 |
| R36 | An organisation's approval covers that organisation only; its own governance body may approve at level 3 for its own use, as an ICB's CDG does for its ICB. | 2026-12-09 |
| R37 | **Reverses a settled decision**, the owner's own (briefing, "Opt-outs apply to local definitions only"; was R4-era rule 8): a subscriber may opt out of any phenotype whose data points would be visible to it, shared ones included. Everything is visible by default; opting out is the subscriber's choice, in its own file. | 2026-12-09 |
| R38 | Level 4 needs replication in at least two ICBs (not any two organisations). | 2026-12-09 |
| R39 | Keys (OQ48): every subscriber receives the same pseudonymised keys to begin with (as now on the platform), GSTT included. Later each subscriber can be moved to its own keys independently. Built as a key set per subscriber in `governance/subscribers.yml`: subscribers in one set share keys; giving a subscriber its own set moves it to its own keys. The repo's placeholder remap, which made keys differ per subscriber, changes to follow this (stage C2). | 2026-12-09 |
| R40 | An opt-out hides only that phenotype's own rows for that subscriber (OQ49): departure closure and phenotypes built from it are unchanged. | 2026-12-09 |
| R41 | A phenotype version freezes at its first approval or at release, whichever comes first (OQ52). `dpengine scope --base` refuses a change to a frozen version: add version N+1. | 2026-12-09 |
| R42 | An amendment to a frozen version (`governance/amendments.yml`) is decided by LDS and agreed by every authority that approved the version (OQ53). `dpengine validate` checks `agreed_by`. | 2026-12-09 |
| R43 | `contesting_groups` are pinned (OQ54). They exist only in legacy (non-assertion) mode, name status labels rather than group files, and sit in the definition's own YAML, so the version's hash already covers them: no separate pin is needed. | 2026-12-09 |
