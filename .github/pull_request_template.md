## What changes
<!-- One owner per PR: one ICB's local definitions (and its own subscription file), certified definitions, or platform files. -->

- Definition id(s):
- Type: <!-- status | measurement | relational | accounting | constellation | convergence -->
- Class: <!-- local | certified -->
- Change kind: <!-- new | new version | promotion (stage change) | deprecation | opt-out | engine/platform -->
- Stage requested: <!-- uat | local | certified | deprecated -->

## Why
<!-- Clinical or analytical rationale; link the proposal issue for certified definitions. -->

## Checklist
- [ ] `make generate` run and the generated files committed
- [ ] `make ci` passes locally (lint, tests, guards, DuckDB build as nel and sel)
- [ ] `CHANGELOG.md` entry added
- [ ] Lineage is populated for every row; `lds_first_seen` comes from source load metadata
- [ ] Worked example or expected-results seed added or updated (behaviour changes)
- [ ] Changing an existing rule: new version, and the old-against-new comparison is attached
- [ ] Synthetic data only: no real patient data, account names or credentials
