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

## Resolved

| ID | Decision | Date |
| --- | --- | --- |
| R1 | `dpengine` stays in this repository for now. It does not go into `lds.core.engine`; it may become its own engine repository later. | 2026-12-04 |
| R2 | GitHub team names are left unconnected to begin with; CODEOWNERS keeps placeholder team names. | 2026-12-04 |
