## What changes
<!-- One owner per PR: one ICB's phenotypes (and its own subscription file), LDS-owned phenotypes, or platform files. -->

- Definition id(s):
- Type: <!-- status | measurement | relational | accounting | constellation | convergence -->
- Owner: <!-- lds | your ICB -->
- Provenance (OLAF: the level of the body responsible for the definition): <!-- national | london | local -->
- Change kind: <!-- new | new version | lifecycle change | retirement | adoption by LDS | opt-out | engine/platform -->
- Lifecycle requested: <!-- draft | uat | released | retired -->

## Why
<!-- Clinical or analytical rationale; link the proposal issue for LDS-owned phenotypes. -->

## Checklist
- [ ] `make generate` run and the generated files committed
- [ ] `make ci` passes locally (lint, tests, guards, DuckDB build as nel and sel)
- [ ] `CHANGELOG.md` entry added
- [ ] Lineage is populated for every row; `lds_first_seen` comes from source load metadata
- [ ] Worked example or expected-results seed added or updated (behaviour changes)
- [ ] Changing a released or approved version: a new version (`dpengine new-version`), with the difference from the old one described (the comparison report is not built yet)
- [ ] Synthetic data only: no real patient data, account names or credentials
