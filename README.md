# lds.datapoints

Framework repository for the **Data Points** service on the London Data Service (LDS). Partner ICB analysts author dbt models that produce standardised data points about entities (patients) from OLIDS and commissioning datasets. LDS builds, governs and presents them.

**Status: v0 scaffold.** Everything here runs locally on DuckDB with synthetic data. The Snowflake targets and pipelines are untested placeholders. See `docs/known-gaps.md` before relying on anything.

## Six data point types
status, measurement, relational, accounting, constellation (different concepts combined) and convergence (the same concept combined across sources; it lands in the table of the type it converges, with `derivation = converged`).

## Quick start
```bash
pip install -e "engine[dev]" dbt-core dbt-duckdb
dpengine validate                 # definitions, governance files, contracts
dpengine generate --check         # generated files are current
dbt build --profiles-dir .        # builds on DuckDB with synthetic data, runs all tests
dbt build --profiles-dir . --vars '{dp_subscriber: sel}'   # see the presentation layer as another subscriber
```

## How it fits together
- `models/definitions/` : what contributors write. Certified (`certified/<domain>/<id>/`) or local (`local/<icb>/<id>/`). A SQL model plus a `meta.dp` block in the YAML.
- `engine/` : `dpengine`, validates definitions and generates the registry, canonical unions, convergence SQL, opt-outs, PMI.
- `macros/` : contracts (generated), helpers, `dp_converge_status`, `dp_present`.
- `models/canonical/` : one table per type, prod and uat streams. `models/presented/` : per-subscriber secure views.
- `governance/` : subscribers, quorum rules, subscriber-owned opt-outs.
- `data/synthetic/`, `seeds/expected/`, `tests/` : worked examples with expected results.

Start with `docs/authoring-guide.md` and the QOF diabetes example (three component sources plus convergence).

## Delivery
Pipelines start in Azure DevOps (`azure-pipelines/`); GitHub Actions equivalents for the PR checks are in `.github/workflows/`. Governance (CODEOWNERS, rulesets, quorum) is described in `docs/governance-setup.md`.
