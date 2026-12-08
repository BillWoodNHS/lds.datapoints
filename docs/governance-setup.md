# Governance setup (GitHub and Azure DevOps)

Not configured by this repo: these are settings an organisation owner applies.

## GitHub

Status: the repository is on a personal account, public, with `main` unprotected, and the team
names below are placeholders not yet connected (docs/open-questions.md OQ1, OQ3). The settings the
CI checks rely on are listed in `docs/checks.md`.

Organisation notes (for OQ1):
- CODEOWNERS and team-based review need teams, and only organisation **members** can be in teams:
  ICB analysts must be members, not outside collaborators.
- Set the organisation's base permission to "No permission" so a new ICB member sees only the
  repositories their team is given, and require two-factor authentication (and SSO if available).
- Give partner teams **Write** on this repository (branches, not forks); the ruleset on `main`
  stops direct pushes.
- After a transfer, update the Azure DevOps service connection and any submodule URLs, and install
  any GitHub Apps the team uses on the organisation.
- Teams: `lds-datapoints-engine`, `lds-datapoints-stewards` (LDS-owned phenotypes), one `lds-datapoints-<icb>` per subscriber (see `governance/subscribers.yml`).
- `.github/CODEOWNERS` routes review. Note: a line listing several teams is satisfied by ANY one of them.
- Ruleset on `main`: require PR, code-owner review, required status checks (see `docs/checks.md`; `partner-quorum` once built), linear history, merge queue, bypass for the engineering team in pull requests only.
- `partner-quorum` is a custom check (to be built) that reads `governance/quorum.yml` and requires an approval from each required team. Until it exists, changes to LDS-owned phenotypes need manual verification.
- For releases on GitHub Actions: chained deployment environments, one per partner team, each with required reviewers.
- Untrusted SQL: use `pull_request` (not `pull_request_target`), no secrets in PR checks, least-privilege role for any sandbox, file allowlist per contributor team.

## Azure DevOps (current)
- PR validation: `azure-pipelines/pr-checks.yml` as a required build policy.
- UAT stream on merge to main; production release through environment `datapoints-prod` with one approval check per partner team, "All approvers must approve".
- Secrets in variable groups `lds-datapoints-uat` and `lds-datapoints-prod`.
