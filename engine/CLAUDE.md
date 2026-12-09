# dpengine: notes for agents

The validator, generators, scaffolder, guards and scope check for this repository. It stays in
this repository for now (it will not move into `lds.core.engine`; it may become its own repository
later), so keep it self-contained: depend only on `pyyaml` and `jsonschema`.

- Fix a bug with a test that fails first (`engine/tests/`). Run `make test`; never lower
  `fail_under` in `engine/pyproject.toml`.
- After any generator or contract change, run `make generate` from the repository root and commit
  the regenerated files with the change, then `make build` and `make build-sel`: the seeds in
  `seeds/expected/` are the specification.
- `freeze.py` reads the base branch with this engine. A change to the layout of definitions, status
  groups, value sets or approvals raises `DEFINITION_FORMAT` in it; otherwise an unreadable base fails
  every pull request. A change to what the hash covers (`assurance.phenotype_parts`, `normalise_sql`)
  changes recorded hashes: say so in the CHANGELOG.
- `contracts.yml` and `dp_meta.schema.json` are the contract with every partner. A change that
  removes or retypes a column, or tightens the schema, breaks existing definitions: say so in the
  CHANGELOG and in the PR, and update `docs/authoring-guide.md`.
- `guards.py` is a security control on untrusted SQL. Loosen a guard only with a test showing the
  valid SQL it was rejecting, and keep it erring towards rejection. Update `docs/checks.md` and
  `models/definitions/CLAUDE.md` with any change to what a definition may contain.
- `status_groups.py`, `macros/dp_resolve_status.sql` and the generators in `generate.py` are the status
  engine; its behaviour is specified by `seeds/expected/expected_status_resolution.csv` and
  `expected_quality_flags.csv`. Change them with a worked example. The generator picks a resolution
  strategy per point (`choose_strategy`); a new shortcut needs its argument in status-endings.md
  section 8.1 and the generated `tests/generated/test_*__agrees.sql` check against `recursive`.
- `scope.py` decides who owns a path; keep it in step with `.github/CODEOWNERS` and `docs/checks.md`.
- Style: `ruff format` and `ruff check` (configured in `engine/pyproject.toml`), Python 3.10+.
