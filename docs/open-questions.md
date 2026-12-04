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
| OQ14 | Notice period before a deprecated definition stops building. | Not implemented: `deprecated` stops building at once | architecture decision 6 |
| OQ15 | Long-term home of deployment: Azure DevOps or GitHub Actions? | ADO for UAT and production; GitHub Actions for PR checks | architecture decision 2 |
| OQ16 | **One CHANGELOG for many partners.** Every PR edits `CHANGELOG.md`, which will conflict in the merge queue. Move to one file per change (fragments) collected at release? | `dpengine scope --require-changelog` requires an edit to `CHANGELOG.md` | setup review, Dec 2026 |
| OQ17 | **Where environment-specific names live.** `lds.core.engine` keeps them only in `environments/<env>.yml`; here they are in `profiles.yml` (env-var defaults) and `governance/subscribers.yml` (accounts). | Placeholders in both files | setup review, Dec 2026 |
| OQ18 | **Supply chain:** pin GitHub Actions to commit SHAs, and lock transitive Python dependencies (pip-tools or uv)? | Actions by major tag, top-level Python pins; Dependabot for both | setup review, Dec 2026 |
| OQ19 | Enforce the branch convention `dp/<owner>/<name>`? | Documented, not checked | architecture section 5 |
| OQ20 | SQL lint renders on DuckDB. Also lint the Snowflake rendering once `dbt-snowflake` compiles without an account? | DuckDB only | setup review, Dec 2026 |
| OQ21 | **Status endings, remaining details** ([design/status-endings.md](design/status-endings.md), section 7): the convergence rules (`pooled`, `any_of`, `all_of`, `min_n`). The model itself is decided (R8). | Proposal; nothing built. Endings are written per definition and `contesting_groups`, `expiry_days`, `direction` are ignored | owner's questions, Dec 2026 |
| OQ22 | End date of a contested, progressed or regressed period: the day before the new status starts, or the same day? | Proposed: day before (inclusive end dates, as convergence uses) | status-endings.md |
| OQ23 | Conflicting evidence *within one source* on the same clinical date (two GP codes on one day). Between sources the higher-ranked source wins (R10). | Proposed: later recorded date wins, then the group's value order | status-endings.md, section 3.3 |
| OQ24 | Disallowed transitions (never smoked after current smoker). | Proposed: not applied; reported as a data-quality flag | status-endings.md, S2 |
| OQ25 | Per-source `can_reopen` in a convergence: may a later record from a source such as APC reopen a status another source ended (status-endings.md, section 3.6)? | Proposed: a setting per source, default true; false for APC and SUS on condition registers | status-endings.md, K2 |
| OQ26 | Expiry counted from the period start (fixed duration, e.g. pregnancy) or from the last evidence (assumed true while re-recorded, e.g. homelessness): status-endings.md, section 3.7. | Proposed: chosen per status group, no default | status-endings.md |
| OQ27 | **Death source:** a certified `pds.death` point ending every status with `entity_terminated`. | None: a patient who dies shows `departure_of_entity` to every commissioner | status-endings.md, K4 |
| OQ28 | Value sets in a public repository: SNOMED CT and dm+d licensing (codes only, or descriptions too), and files over 500 KB. | Proposed: codes only; large sets wait for the ontology project | structure-and-value-sets.md |
| OQ29 | Interface with the ontology dbt project (Guy's and St Thomas' AI centre): columns, id format, versioning. | Proposed shape: `value_set_id, value_set_version, code_system, code` | structure-and-value-sets.md |
| OQ30 | **Structure** ([design/structure-and-value-sets.md](design/structure-and-value-sets.md)): id and folder scheme, certification as a new definition with `supersedes`, folders for status groups and value sets. | Proposal; current layout has no domain level under `local/<icb>/` and no folder checks | owner's questions, Dec 2026 |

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
