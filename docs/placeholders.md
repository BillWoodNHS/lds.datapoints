# Placeholders awaiting confirmation

Names and values that work today but are not final. Each is replaced in one place once confirmed;
remove the row then. Undecided *behaviour* is in [open-questions.md](open-questions.md). This is a
public repository: real account names and ids are confirmed here only once OQ1 and OQ17 decide
where they may live.

| Placeholder | Where | Who confirms | Used for |
| --- | --- | --- | --- |
| `commissioner_id` (`NEL`, `NCL`, ...) | `governance/subscribers.yml` | LDS data engineering, with the PDS commissioning data | Joining subscribers to the entitlement timeline and `reference.practice_icb` / `lsoa_icb` |
| `accounts` (`NEL_ICB_ACCOUNT`, ...) | `governance/subscribers.yml` | LDS platform team | Matching `CURRENT_ACCOUNT()` to a subscriber in `dp_present` |
| `github_team` (`lds-datapoints-<icb>`) | `governance/subscribers.yml` | Organisation owner (OQ3) | partner-quorum (not built) |
| `@lds-org/lds-datapoints-*` teams | `.github/CODEOWNERS` | Organisation owner (OQ1, OQ3) | Review routing. Inactive until the teams exist |
| `dp_key_salt: dev-salt-not-for-production` | `dbt_project.yml` vars | LDS data engineering, IG | The salted-hash stand-in for the per-subscriber key remap (`dp_remap_key`); to be replaced by the LDS mapping table |
| `dp_as_of_date: 2026-12-01` | `dbt_project.yml` vars | LDS data engineering (OQ9) | Accounting window anchor on dev; the release pipeline passes the build date |
| `LDS_DP_PR_BUILD`, `LDS_DP_BUILD` (roles) | `profiles.yml` defaults | LDS platform team | dbt roles for the `pr`, `uat` and `prod` targets |
| `LDS_DP_PR_WH`, `LDS_DP_WH` (warehouses) | `profiles.yml` defaults | LDS platform team | Warehouses, with a resource monitor on the PR one |
| `LDS_DATAPOINTS` (database), `dp`, `pr_sandbox` (schemas) | `profiles.yml` defaults | LDS platform team | Target database and base schemas |
| `lds-datapoints-uat`, `lds-datapoints-prod` (variable groups); `datapoints-prod` (environment) | `azure-pipelines/` | LDS platform team | Snowflake secrets and the all-partner approval check |
| Quorum rules | `governance/quorum.yml` | Certification board (OQ4, OQ11) | partner-quorum (not built) |
| 500 KB file limit | `.pre-commit-config.yaml` | LDS data engineering | Stops extracts being committed by accident |
| Coverage floor 80% | `engine/pyproject.toml` | LDS data engineering | Only goes up |
| Value sets `qof.diabetes_dx`, `qof.diabetes_resolved` (one code each, version `1`) | `seeds/value_sets/certified/qof/` | Clinical reviewers | Synthetic stand-ins for the QOF clusters |
