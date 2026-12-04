# Workflows

- `pr-checks.yml`: lint, engine tests, generated-file and guard checks, DuckDB builds as `nel` and
  `sel`, the one-owner `scope` check and dependency review. No secrets. Each step is a Makefile
  target, shared with `azure-pipelines/pr-checks.yml`.
- `codeql.yml`: static analysis of the engine (Python) and of these workflows.

Deployment (UAT stream, production release) is in `azure-pipelines/` for now. See `docs/checks.md`.
