# Checks and guardrails

What runs on every pull request, what it protects, and how to run it yourself. Every check is a
`Makefile` target, and both `.github/workflows/pr-checks.yml` and `azure-pipelines/pr-checks.yml`
call those targets, so the two pipelines run the same commands.

```bash
make setup            # once: .venv, pinned tools (requirements-dev.txt), the pre-commit hook
. .venv/bin/activate
make ci               # lint, test, check, build (nel), build-sel, build-incremental: the definition of done
make scope            # one owner per change, with a CHANGELOG entry (BASE=origin/main)
```

## ✅ Pull request checks

| Job (GitHub) / step (ADO) | Make target | What it does | Design doc check |
| --- | --- | --- | --- |
| `lint` | `make lint` | All pre-commit hooks on all files (below) | `lint` |
| `test-and-build` | `make test` | Engine tests, coverage floor in `engine/pyproject.toml` (only goes up). Includes `engine/tests/test_docs.py`: every setting and fixed value documented in `docs/reference/`, every relative link and anchor in the docs resolves, every Mermaid block names a diagram type and holds no `;`, every alert (`> [!NOTE]` and the rest) will render | |
| | `make check` | `dpengine generate --check` (generated files current) and `dpengine validate` ([what it checks](#-what-dpengine-validate-checks)) | `manifest-schema`, `generated-fresh`, `file-allowlist` |
| | `make build` | `dbt build --full-refresh` on DuckDB as `nel` (from scratch every time: no incremental state or stale seed carried over) (contracts, unit and data tests, expected-results seeds, generated key tests: `data_point_key` with `definition_version` unique in every canonical table, the key alone in production), then `dpengine validate --manifest`: declared `sources` and `inputs` equal what the SQL uses | `pr-build`, `dbt-parse-compare` |
| | `make build-sel` | The same build presented as `sel` (opt-outs, departure closure from the other side) | `pr-build` |
| | `make build-incremental` | `scripts/check-incremental.sh`: builds the incremental accounting example five times in its own database (`target/incremental.duckdb`, through `DP_DUCKDB_PATH`; the ECDS file through the var `dp_ecds_attendances_csv`), incrementally after a skipped periods build and with the as-of date moving forward and back, after rows are deleted from the source (the definition and store refreshed in full), and compares its periods with a full build each time ([accounting at scale](design/accounting-at-scale.md)) | `pr-build` |
| `scope` | `make scope` | One owner per change and a `CHANGELOG.md` entry (below) | `changelog` |
| `dependency-review` | | Fails on dependencies with known moderate-or-worse vulnerabilities | |
| `codeql` (separate workflow) | | Static analysis of the engine and of the workflows | |

Not built yet: `partner-quorum` (needs the GitHub teams), `comparison-report` (old against new for
a changed rule), and a `lineage-check` that inspects evidence-set structure (today the canonical
tables test that lineage is not null, and that `end_reason` never holds `departure_of_entity`). See `docs/known-gaps.md`.

## 🔍 What `dpengine validate` checks

`make check` runs it; so does the pre-commit hook. Errors fail the build; warnings are printed.

- **Definitions:** the `meta.dp` JSON Schema ([definition reference](reference/definition.md)),
  column contracts and declared attributes (after the contract, with their types; named and typed by
  the rules in the [definition reference](reference/definition.md#attributes); only ever added within
  an id; on a status phenotype each declares `take: start | end`, refused on other types and never
  changed within an id; generated dbt tests check one assertion per record, date and value), per-phenotype views (a released id keeps its production view, names unique among models,
  `own_view` not on hidden phenotypes; [reference](reference/definition.md#present)), naming, path, domain and owner (`lds/<domain>/`, `<org>/<domain>/`: folders
  follow the owner), `supersedes` (LDS-owned only, naming an existing ICB phenotype), no
  hand-written convergence SQL, one released version per id. An accounting definition declares
  `meta.dp.accounting`; `accounting.incremental: true` and the hook `{{ dp_since() }}` in its SQL go
  together, only on accounting definitions; the hook is `col >= {{ dp_since() }}` where `col` gives
  `lds_first_seen`, and an incremental definition does not roll up (`group by`, `select distinct`,
  `qualify`, `having`, a window, `dp_lineage_json()`; comments and strings ignored)
  ([accounting at scale](design/accounting-at-scale.md)). No definition may `ref()` the engine's own
  models (`__steps`, `__events`, `__periods_build`). `pmi.columns` names columns of the latest shape
  or declared attributes, each once; `pmi.promote` is refused on hidden phenotypes, and on relational
  ones whose cardinality allows a patient several targets ([reference](reference/definition.md#pmi)).
  A relational phenotype declares `relationship.cardinality`; `generate` writes
  `tests/generated/test_<model>__cardinality.sql` for each side of one (R59), and
  `tests/test_no_patient_targets.sql` refuses patient targets until they are remapped (R62).
- **Value sets:** file shape, folder, owner (an organisation), versions; `terminology` pins equal
  the `dp_value_set()` calls and respect ownership; value set provenance.
- **Status groups:** schema, folder, owner, values named by rules, one rule per transition, remaps
  that agree with the group's own rules; a warning for a value nothing can follow.
- **Status resolution settings:** assertion mode, `ended_by` ownership and type, terminal groups,
  `pooled` components in one group, no per-value convergence of multi-value groups, the death point.
- **References and lifecycle:** convergence and constellation references; a phenotype reads only
  inputs built where it is built; nothing built reads a retired one.
- **Governance files:** organisations; subscribers (each an organisation, with a cut and a key
  set); owners (each an organisation); opt-outs (each subscription file is valid YAML, a mapping, with `exclude`
  a list; the subscriber and phenotype exist, and a subscription file names only its own subscriber,
  the one its file name and CODEOWNERS protect).
- **Assurance:** approval records (authority, level, use, scope, content hash; the weakest input);
  the minimum record each version's assurance level needs (`minimum_record`); amendments name every
  approving authority (R42).
- **The record:** citations (publisher, fidelity, `modifications` unless as published),
  `variant_of`, no email in `contact_role`, the definition authority's level against the provenance
  (`definition_levels`). Warnings: a national phenotype with no national-fidelity citation, a past
  `review_by`, an approval whose hash no longer matches (R44), an authority not yet established.
- **Guards** on partner SQL and YAML (below).

## 🧹 Lint (pre-commit)

`.pre-commit-config.yaml`. Every hook runs a tool pinned in `requirements-dev.txt`, from your
virtualenv, so local runs and CI agree. Generated files are excluded from fixers and linters:
`dpengine generate --check` owns them.

| Hook | Scope | Notes |
| --- | --- | --- |
| Large files (500 KB), private keys, merge markers, case conflicts | all files | Backs up GitHub secret scanning; stops extracts being committed by accident |
| End of file, trailing whitespace, LF endings | text files except `data/`, `seeds/` and generated files | |
| `ruff check`, `ruff format` | `engine/` | Same rule set as `lds.core.engine` (`E, F, I, B, UP`) |
| `yamllint --strict` | all YAML | `.yamllint.yml`. Aligned flow mappings in `governance/` are allowed |
| `sqlfluff lint` | hand-written models under `models/` | `.sqlfluff`. dbt templater on the DuckDB dev target (no Snowflake connection). Lower-case keywords and identifiers, 2-space indent, explicit `as` for table and column aliases, explicit join types (`inner join`), 120-character lines |
| `dpengine generate --check`, `dpengine validate` | when models, macros, governance or engine change | |

`sqlfluff fix <file>` fixes most layout findings for you.

## 🔒 Guards on partner SQL (`dpengine validate`)

> [!IMPORTANT]
> Partner SQL runs in LDS's Snowflake account against sensitive data, so a pull request is untrusted
> code. `engine/dpengine/guards.py` rejects anything a definition does not need. These checks are
> lexical and deliberately strict: **they are defence in depth, not the boundary**. The boundary is
> the least-privilege build role, which can read only the declared source schemas and create objects
> only in `dp_*` (and `pr_<number>`) schemas. That role is not built yet ([known gaps](known-gaps.md)).

| Guard | Rejects |
| --- | --- |
| File allowlist | In `models/definitions/`: anything but `.sql`, `.yml`, `.md`, and `.csv` inside a `fixtures/` folder. A `.sql` with no registered `meta.dp` definition. In `data/`: anything but CSVs under `data/synthetic/` |
| Jinja | Tags other than `set`, `if`, `for` (so no `macro`, `call`, `do`); `run_query`, `statement`, `adapter`, `env_var`, `config`, `execute`, `api`, `target`, `graph`, `load_result`, `load_relation`, `modules`, `flags`, `context`, `builtins`, `return`; `__` attribute access; `var()` other than `dp_as_of_date`. Jinja inside SQL comments is checked too, because dbt still renders it |
| Statements | Anything but one select: `;`, `create`, `alter`, `drop`, `grant`, `revoke`, `insert`, `update`, `delete`, `merge`, `truncate`, `copy`, `call`, `execute`, `undrop` |
| Reads | `from` or `join` of anything but `{{ source() }}`, `{{ ref() }}`, a CTE in the same model, a subquery, or `unnest` / `flatten` / `generate_series` / `range`. No comma joins, no `identifier()` |
| Properties YAML | Any Jinja (`{{`, `{%`, `{#`): dbt renders descriptions and test arguments with `env_var` in scope. Top-level keys other than `version`, `models`, `unit_tests` (so no `sources:` that point at new tables); model `config` other than `contract`, `group`, `meta`, `tags`, `docs` (so no hooks, materialisation, schema, database, alias or grants); unit-test fixtures with `format: sql` |
| Value set YAML (`seeds/value_sets/`) | Anything but `version` and one seed with `name`, `description` and `config.meta.value_set`; column types and schema come from `dbt_project.yml` |

A false positive (valid SQL rejected) is a bug in the guard: raise an issue with the snippet, and
the fix comes with a test in `engine/tests/test_guards.py`.

## 👤 One owner per change (`dpengine scope`)

`engine/dpengine/scope.py` classifies each changed path and fails when a pull request mixes owners.
It needs no GitHub teams, so it works before the teams are connected.

| Scope | Paths |
| --- | --- |
| `owner:<org>` | `models/definitions/<org>/**`, `seeds/value_sets/<org>/**`, `status_groups/<org>/**`: a partner organisation's (an ICB, a provider, ...) |
| `subscription:<subscriber>` | `governance/subscriptions/<subscriber>.yml` |
| `owner:lds` | `models/definitions/lds/**`, `seeds/value_sets/lds/**`, `status_groups/lds/**` |
| `approval:<authority>` | `governance/assurance/<authority>/**`: one approving authority's records (R31) |
| `generated` | `models/canonical/**`, `models/generated/**`, `models/phenotypes/**`, `macros/generated/**`, `tests/generated/**`, `docs/catalogue.md`, `docs/status-groups.md`, `docs/phenotypes/**` (not owned) |
| `platform` | everything else |

Fails when a change touches more than one partner organisation, mixes an organisation's files with platform files, or carries
a subscription change with anything but that organisation's phenotypes. Allowed: one organisation's phenotypes with
its own subscription file; an ICB's plus LDS-owned (an adoption by LDS); platform plus LDS-owned
(an engine change with its worked examples). An approval travels alone (with generated files and a
`CHANGELOG.md` line), never with the logic it approves, another authority's records or platform
files. A `CHANGELOG.md` line is required.

A platform-wide change that has to touch partner files (a lint or contract change applied to every
definition, as in the first hardening change) fails `scope` by design. Merge it through the
ruleset's bypass list, given to the engineering team for pull requests only, so the exception is
visible in the audit log. Do not add a label or branch-name escape: partners with write access
could use either.

## 🧊 Frozen versions (`dpengine scope --base`)

With `--base`, `dpengine scope` checks that frozen versions are unchanged
(`engine/dpengine/freeze.py`, R41): every phenotype version that is released or has an approval at the
base must compute the same in the pull request. It compares the SQL (SQL comments and spacing
aside, but not a comment holding Jinja code, which dbt still runs, nor anything inside a string), the
settings, the codes of the pinned value set versions, the pinned status group version and the input
versions, and names what changed and what reads the version. Deleting a frozen version fails too. An
amendment in `governance/amendments.yml` (owned by the platform; `validate` checks that every
approving authority is in `agreed_by`, R42) allows one change, from the version's hash at the base
(`from_hash`) to its new hash (`to_hash`). Amendments are read at the base, so one must be merged
before the change it allows. The check fails closed: a base it cannot fetch or read is an error. The
one exception is a base in an older definition format (`DEFINITION_FORMAT` in `freeze.py`, raised by
the platform pull request that changes the layout): then it warns, and the platform reviews that
pull request's changes to frozen versions by hand.

What a pull request should do instead: [change control](concepts/change-control.md).

## 🔧 GitHub settings these checks rely on

These are settings, not files. Apply them once the repository is in its organisation
(`docs/governance-setup.md`):

- Ruleset on `main`: pull request required, code-owner review, stale approvals dismissed, most
  recent push approved, conversations resolved, required checks `lint`, `test-and-build`, `scope`,
  `dependency-review`, `analyse (python)`, `analyse (actions)`; merge queue; linear history; bypass
  only for the engineering team, in pull requests only (for platform-wide changes, above).
- Secret scanning with push protection; Dependabot alerts and security updates; private
  vulnerability reporting.
- Actions: allow GitHub-owned and verified actions only; workflow token read-only by default;
  require approval for workflows from outside collaborators.
- No repository or organisation secrets that `pull_request` workflows could read. Snowflake
  credentials live only in environments restricted to `main` or release tags (or in ADO variable
  groups), and a PR sandbox credential, when built, sits behind an environment that needs an LDS
  reviewer's approval.
