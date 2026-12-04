# Changelog

## Unreleased
- Value sets (R21): interim value sets as seeds in `seeds/value_sets/`, read with
  `{{ dp_value_set('<id>') }}` at the version pinned in `meta.dp.terminology`, unioned by the
  generated `dp_value_sets` model (the shape agreed for the ontology project). The validator checks
  files, ownership and pins; `dpengine scope --base` rejects changes to pinned versions. The
  `reference.value_sets` source is gone. **Breaking:** `terminology` entries are now
  `{value_set, version}`.
- Guards: Jinja is rejected anywhere in partner YAML (dbt renders descriptions with `env_var` in
  scope).
- Structure (R19): local ids and folders gain a domain (`local/<icb>/<domain>/`), the NEL example
  becomes `nel.segmentation.diabetes_frequent_ae`; the validator checks folder, domain and owner
  against the id, `supersedes` (certified only) and warns on references to deprecated definitions;
  convergence SQL is generated into `models/generated/convergence/`; `dpengine generate` writes
  `docs/catalogue.md`; `dpengine scope` notes new domains. **Breaking for local definitions:** move
  them under a domain folder and rename their ids.
- Design proposals for decision: `docs/design/status-endings.md` (how statuses end, worked through
  smoking and CKD scenarios) and `docs/design/structure-and-value-sets.md` (ids, folders, domains,
  certification, interim value sets). Owner decisions recorded as R3 to R7 in
  `docs/open-questions.md`; new questions OQ21 to OQ30.
- Status endings: evidence-based model adopted (R8), local points may be ended by certified points
  (R9), sources ranked for same-day ties in convergence (R10); `can_reopen` and expiry kinds
  explained (sections 3.6 and 3.7).
- Status endings v0.2: decisions R11 to R16 (convergence rules, contested end date, same-source
  ties, `can_reopen`, per-point expiry, death as an early converged point); proposals for
  implausible evidence (section 3.8) and death (section 3.5).
- Status endings: implausible-evidence rules adopted (R17); death withdrawal by reading current
  state (R18); `has_quality_flags` proposed (OQ32).

## Unreleased
- Docs: design documents in `docs/design/` with the repo's differences listed; `docs/checks.md`,
  `docs/principles.md`, `docs/open-questions.md`, `docs/placeholders.md`.
- Claude Code context: `CLAUDE.md` at the root and in `models/definitions/`, `engine/`,
  `governance/`; `.claude/settings.json` with a hook that blocks edits to generated files and deny
  rules for Snowflake targets and key files.
- Tooling: pinned `requirements.txt`, `requirements-dev.txt`, `requirements-snowflake.txt`;
  `Makefile` shared by GitHub Actions and Azure DevOps; pre-commit with ruff, sqlfluff (dbt
  templater on DuckDB), yamllint and hygiene hooks; Dependabot; CodeQL; dependency review.
- Engine: guards on partner files (`dpengine validate`): file allowlist, forbidden Jinja, single
  select, reads only through `source()`/`ref()`/CTEs, definition YAML shape. New `dpengine scope`:
  one owner per change, CHANGELOG entry. Registry no longer crashes on YAML that is not a mapping.
  Coverage floor 80%.
- Tests: canonical tables now test `lineage_evidence` is not null and that `end_reason` never holds
  `departure_of_entity`.
- SQL in the worked examples brought to the lint rules (layout and aliasing only; results unchanged).
- `.user.yml` (dbt's per-machine id) removed from git and ignored.

## 0.1.0 (v0 scaffold)
- Engine: validation, generation, scaffolding.
- Contracts for five base types plus convergence (status).
- Worked examples: QOF diabetes (GP, SUS, CSS components; any_of, min_n, all_of convergence), body weight, A&E attendances, registered practice, NEL local constellation.
- Presentation layer: entitlement, visibility bound, departure closure, opt-outs, key remap (placeholder).
