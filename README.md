# lds.datapoints

Framework repository for the **Data Points** service on the London Data Service (LDS). Partner ICB analysts author dbt models that produce standardised data points about entities (patients) from OLIDS and commissioning datasets. LDS builds, governs and presents them.

**Status: v0 scaffold.** Everything here runs locally on DuckDB with synthetic data. The Snowflake targets and pipelines are untested placeholders. See `docs/known-gaps.md` before relying on anything.

## Six data point types
status, measurement, relational, accounting, constellation (different concepts combined) and convergence (the same concept combined across sources; it lands in the table of the type it converges, with `derivation = converged`).

## Quick start
```bash
make setup && . .venv/bin/activate   # pinned tools (requirements-dev.txt) and the pre-commit hook
make ci                              # lint, engine tests, guards, DuckDB build as nel and sel
dbt build --profiles-dir . --vars '{dp_subscriber: sel}'   # the presentation layer as another subscriber
```
`make help` lists every target. `CONTRIBUTING.md` is the contributor workflow; `docs/checks.md`
lists every check and guardrail.

## How it fits together
- `models/definitions/` : what contributors write. Certified (`certified/<domain>/<id>/`) or local (`local/<icb>/<domain>/<id>/`). Domains are listed in the generated `docs/catalogue.md`. A SQL model plus a `meta.dp` block in the YAML.
- `status_groups/` : status groups (values, order, terminal values, implausible-evidence rules). `seeds/value_sets/` : interim value sets.
- `engine/` : `dpengine`, validates definitions and generates the registry, canonical unions, convergence SQL, status resolution, opt-outs, PMI.
- `macros/` : contracts (generated), helpers, `dp_value_set`, `dp_resolve_status` (status periods from evidence), `dp_converge_status`, `dp_present`.
- `models/canonical/` : one table per type, prod and uat streams. `models/presented/` : per-subscriber secure views.
- `governance/` : subscribers, quorum rules, subscriber-owned opt-outs.
- `data/synthetic/`, `seeds/expected/`, `tests/` : worked examples with expected results.
- `docs/design/` : the requirements, architecture and briefing documents. `docs/principles.md`, `docs/open-questions.md`, `docs/placeholders.md` : rules with their checks, undecided questions, placeholder values.
- `CLAUDE.md` (and scoped ones in `models/definitions/`, `engine/`, `governance/`), `.claude/settings.json` : context and guardrails for Claude Code.

Start with `docs/authoring-guide.md`, the smoking and CKD examples (`lifestyle.smoking`, `renal.ckd_stage`: evidence from several sources, resolved by the engine) and the QOF diabetes example (hand-written periods plus convergence).

## Delivery
Pipelines start in Azure DevOps (`azure-pipelines/`); GitHub Actions equivalents for the PR checks are in `.github/workflows/`. Governance (CODEOWNERS, rulesets, quorum) is described in `docs/governance-setup.md`.
