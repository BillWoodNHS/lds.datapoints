# Contributing

## Set up once

```bash
git clone <this repository> && cd lds.datapoints
make setup && . .venv/bin/activate     # Python 3.10+; pinned tools; installs the pre-commit hook
make ci                                # everything should pass before you change anything
```

Everything runs locally on DuckDB with synthetic data: no Snowflake account or credentials needed.
If you use Claude Code, it reads `CLAUDE.md` and `models/definitions/CLAUDE.md`.

## Add or change a definition

1. For a phenotype LDS will own for every subscriber (optional for an ICB's own), raise an issue
   with the "Propose a phenotype" form.
2. Branch as `dp/<owner>/<name>`, then scaffold:
   `dpengine new-definition --type status --owner <icb> --id <icb>.<domain>.<name>`. It starts as
   `lifecycle: draft` with `provenance: local`.
3. Write the SQL (sources via `source()`, other data points via `ref()`) and fill in `meta.dp`.
   See `docs/authoring-guide.md`, and `docs/checks.md` for what CI rejects.
4. `make generate && make ci`, and add a line to `CHANGELOG.md`.
5. Open a pull request and fill in the template. A `draft` builds only on your machine and in PR
   checks; move it to `uat` (UAT stream) and then `released` (production) with reviewed changes.
   Adoption for London is a new LDS-owned phenotype that `supersedes` yours.
6. Changing the rules of an existing definition: add a new version (new model `_vN`,
   `version: N`, lifecycle `uat`) and attach the old-against-new comparison.

**One owner per pull request.** Change one ICB's folder (and, if needed, its own subscription
file), or LDS-owned phenotypes, or platform files: never a mix. `make scope` checks this.

## Review

An ICB's phenotypes need the owning ICB's team and LDS data engineering; LDS-owned phenotypes need
every partner team (`partner-quorum`, not built yet). Team names are placeholders until the
repository is in its organisation. See `docs/governance-setup.md`.
