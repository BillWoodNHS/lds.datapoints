# Governance setup (GitHub and Azure DevOps)

Not configured by this repo: these are settings an organisation owner applies.

## GitHub
- Teams: `lds-datapoints-engine`, `lds-datapoints-certifiers`, one `lds-datapoints-<icb>` per subscriber (see `governance/subscribers.yml`).
- `.github/CODEOWNERS` routes review. Note: a line listing several teams is satisfied by ANY one of them.
- Ruleset on `main`: require PR, code-owner review, required status checks (`pr-checks`, `partner-quorum`), linear history, merge queue, no bypass.
- `partner-quorum` is a custom check (to be built) that reads `governance/quorum.yml` and requires an approval from each required team. Until it exists, certified changes need manual verification.
- For releases on GitHub Actions: chained deployment environments, one per partner team, each with required reviewers.
- Untrusted SQL: use `pull_request` (not `pull_request_target`), no secrets in PR checks, least-privilege role for any sandbox, file allowlist per contributor team.

## Azure DevOps (current)
- PR validation: `azure-pipelines/pr-checks.yml` as a required build policy.
- UAT stream on merge to main; production release through environment `datapoints-prod` with one approval check per partner team, "All approvers must approve".
- Secrets in variable groups `lds-datapoints-uat` and `lds-datapoints-prod`.
