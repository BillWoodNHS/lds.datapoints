# lds.datapoints

Framework repository for the **Data Points** service on the London Data Service (LDS). Analysts in partner organisations (ICBs, providers and LDS) author **phenotypes**: dbt models that produce standardised data points about entities (patients) from OLIDS and commissioning datasets. LDS builds, governs and presents them.

The repository is moving to the vocabulary of the OneLondon Shared Analytics Framework (OLAF): a phenotype is the rule, a data point is its value for one person on one date. `docs/olaf-crosswalk.md` maps our terms to OLAF's; `docs/design/olaf-alignment.md` is the plan.

**Status: v0 scaffold.** Everything here runs locally on DuckDB with synthetic data. The Snowflake targets and pipelines are untested placeholders. See `docs/known-gaps.md` before relying on anything.

## Six phenotype types
status, measurement, relational, accounting, constellation (different concepts combined) and convergence (the same concept combined across sources; it lands in the table of the type it converges, with `derivation = converged`). Constellations and convergences are OLAF composite phenotypes; the rest are phenotypes.

## Quick start
```bash
make setup && . .venv/bin/activate   # pinned tools (requirements-dev.txt) and the pre-commit hook
make ci                              # lint, engine tests, guards, DuckDB build as nel and sel
dbt build --profiles-dir . --vars '{dp_subscriber: sel}'   # the presentation layer as another subscriber
```
`make help` lists every target. `CONTRIBUTING.md` is the contributor workflow; `docs/checks.md`
lists every check and guardrail.

## How it fits together
- `models/definitions/` : what contributors write: one folder per phenotype, under its owner: `lds/<domain>/<id>/` (shared by every subscriber) or `<icb>/<domain>/<id>/`. Each carries an OLAF `provenance` (national, london, local) and a `lifecycle` (draft, uat, released, retired). Domains are listed in the generated `docs/catalogue.md`. A SQL model plus a `meta.dp` block in the YAML.
- `status_groups/` : status groups (values, order, terminal values, implausible-evidence rules). `seeds/value_sets/` : interim value sets.
- `engine/` : `dpengine`, validates phenotype definitions and generates the registry, canonical unions, convergence SQL, status resolution, opt-outs, PMI.
- `macros/` : contracts (generated), helpers, `dp_value_set`, `dp_resolve_status` (status periods from evidence), `dp_converge_status`, `dp_present`.
- `models/canonical/` : one table per type, prod and uat streams. `models/presented/` : per-subscriber secure views.
- `governance/` : partner organisations, subscribers, subscriber-owned opt-outs, approving authorities and their approvals (`assurance/`), amendments to frozen versions, platform settings (`platform.yml`) and quorum rules. Every setting is in `docs/reference/governance.md`.
- `data/synthetic/`, `seeds/expected/`, `tests/` : worked examples with expected results.
- `docs/design/` : the requirements, architecture and briefing documents, and the OLAF alignment plan. `docs/principles.md`, `docs/open-questions.md`, `docs/placeholders.md` : rules with their checks, undecided questions, placeholder values.
- `CLAUDE.md` (and scoped ones in `models/definitions/`, `engine/`, `governance/`), `.claude/settings.json` : context and guardrails for Claude Code.

Start with `docs/overview.md` (the system in plain English, one patient followed through it) and `docs/README.md` (what to read for your role). Authors then read `docs/authoring-guide.md`, the smoking and CKD examples (`lifestyle.smoking`, `renal.ckd_stage`: evidence from several sources, resolved by the engine) and the QOF diabetes example (hand-written periods plus convergence).

## Delivery
Pipelines start in Azure DevOps (`azure-pipelines/`); GitHub Actions equivalents for the PR checks are in `.github/workflows/`. Governance (CODEOWNERS, rulesets, quorum) is described in `docs/governance-setup.md`.
