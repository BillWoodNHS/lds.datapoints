# Principles

The rules this repository is built to, each with what enforces it. Where a check enforces a
principle, a change that breaks it fails CI. Where only review does, the row says so: those are the
first candidates for a new check. Add a row (and its check) when a new principle can be tested.

Run every check with `make ci` and `make scope` (see [checks.md](checks.md)).

## 🧩 Data points

| Principle | Enforced by |
| --- | --- |
| **Column contracts are law.** Every phenotype produces its type's columns, first and in order, with the contract's types, then only the attributes it declares (`meta.dp.attributes`, with their declared types; R45). A convergence produces the status contract. | `dpengine validate` (YAML columns against `engine/dpengine/contracts.yml`); dbt model contracts in `make build` |
| **One released version per phenotype.** `lifecycle: released`, at most one per id. | `dpengine validate` (`_check_versions`); `engine/tests/test_engine.py::test_two_released_versions_rejected` |
| **A phenotype reads only inputs built where it is built.** `released` reads released; `uat` reads uat or released; `draft` reads anything not retired; nothing built reads a retired phenotype. Drafts are in no canonical union. | `dpengine validate` (`_check_lifecycle_reads`); `engine/tests/test_olaf.py` |
| **Folders follow the owner, provenance is a label.** OLAF provenance never moves files. It must match the body responsible for the definition (`definition_authority`, default the owner), through that body's kind, for phenotypes and value sets alike. | `dpengine validate` (`_check_path`; `authority_errors` in `engine/dpengine/organisations.py`, `definition_levels` in `governance/platform.yml`); `dpengine scope`; `engine/tests/test_olaf.py` |
| **Assurance is recorded by the authority, tied to the logic, and no higher than the weakest input.** An approval is its own change in the authority's folder; it names a hash of what it approved (a mismatch warns; the freeze keeps it matching); a composite is no higher than its inputs for the same use and scope. | `dpengine validate` (`engine/dpengine/assurance.py`); `dpengine scope` (`approval:<authority>` alone); CODEOWNERS on `governance/assurance/<authority>/`; `engine/tests/test_assurance.py` |
| **The record grows with the trust asked of it.** A phenotype carries the minimum record its assurance level needs; descriptive fields never disturb an approval; the body responsible for the definition matches its provenance; no email in a public record. | `dpengine validate` (`engine/dpengine/record.py`, `minimum_record` and `definition_levels` in `governance/platform.yml`); `engine/tests/test_minimum_record.py` |
| **Sources by `source()`, data points by `ref()`.** A definition reads nothing it has not declared. | `dpengine validate --manifest` (declared `sources`/`inputs` against the SQL); the read guard in `guards.py`; the build role's grants (not yet built) |
| **Lineage on every row,** at record level, with evidence sets. | `not_null` on `lineage_evidence` in every canonical table (`models/canonical/schema.yml`); evidence-set structure: review only (`lineage-check` not built) |
| **`lds_first_seen` comes from source load metadata,** never build time. | Review only. Known exception: `pds.registered_practice` (open-questions.md, OQ8) |
| **No `departure_of_entity` in canonical data.** Applied only in `dp_present`, per subscriber. | `accepted_values` on `end_reason` in the canonical status tables (`models/canonical/schema.yml`); `tests/test_departure_closure_nel.sql` for the presented side |
| **A subscriber may opt out of any phenotype visible to it, and the opt-out hides only that phenotype's rows** (R37, R40). Opt-outs belong to the subscriber who opts out. | `dpengine validate` (`_check_governance`: the subscriber and phenotype exist, and a subscription file names only its own subscriber); `engine/tests/test_organisations.py`; `tests/test_optout_hides_only_its_phenotype.sql`; CODEOWNERS on `governance/subscriptions/` |
| **Owners and authorities are partner organisations; only subscribers receive data.** | `dpengine validate` (`engine/dpengine/organisations.py`: owners, subscribers, authorities); `engine/tests/test_organisations.py` |
| **A subscriber filtered by use sees only phenotype versions approved for one of its uses,** by an authority whose scope covers it, at the level the use needs. Off until switched on. | `dpengine generate` (`dp_use_filter`); `tests/test_use_filter_nel.sql`; `engine/tests/test_use_filter.py` |
| **Subscribers in one key set receive the same keys.** | `tests/test_key_sets.sql`; `tests/test_gstt_receives_sels_cut.sql` |
| **Expected results are the specification.** Every behaviour change comes with a worked example and an expected-results seed. | `seeds/expected/` and the singular tests in `tests/`; adding them: review |
| **Status endings are the engine's.** Definitions supply evidence; the engine builds periods and applies contesting, progression, regression, expiry, `ended_by` and death, once, for everyone. | `dpengine validate` (assertion mode, groups, endings, ownership); expected results in `seeds/expected/expected_status_resolution.csv` (`tests/test_status_resolution.sql`) |
| **A faster path gives the same answer.** A point resolved without the full recursion (`single_pass`, `collapsed`) produces exactly the steps the recursion would. | `tests/generated/test_*__agrees.sql` (every row against `strategy='recursive'`); `engine/tests/test_status_engine.py` (strategy choice) |
| **Implausible evidence is never silently accepted or dropped.** Every rule that fires is in `dp_quality_flags`; periods resting on adjusted evidence carry `has_quality_flags`. | `seeds/expected/expected_quality_flags.csv` (`tests/test_quality_flags.sql`) |
| **Value sets are pinned and immutable.** A definition reads codes only through `dp_value_set()`, at the version it pins; a pinned version never changes. | `dpengine validate` (pins equal calls; versions exist; ownership), `dpengine scope --base` (the freeze covers the codes of pinned versions); `engine/tests/test_value_sets.py` |
| **Approved means fixed.** Once a phenotype version is released or approved, what it computes cannot change: its SQL, settings, and the value set, status group and input versions it pins. A change is a new version, which starts unapproved; a real error is fixed only by an amendment LDS and every approving authority agree (R41, R42). | `dpengine scope --base` (`engine/dpengine/freeze.py`); `dpengine validate` (pins exist; amendments name every approving authority); `engine/tests/test_frozen_versions.py` |
| **Portable SQL.** Everything runs on DuckDB and Snowflake. | DuckDB: `make build`. Snowflake: not verified (known-gaps.md) |

## 🔧 Generation

| Principle | Enforced by |
| --- | --- |
| **Never hand-edit generated files.** Change definitions, governance files or the engine and run `dpengine generate`. | `dpengine generate --check` in `make check` and pre-commit; the Claude Code hook in `.claude/hooks/` |
| **Convergence SQL is generated,** never written. | `dpengine validate` (no SQL beside a convergence YAML; output in `models/generated/convergence/`) and `generate --check` (content) |

## 🔒 Untrusted SQL

| Principle | Enforced by |
| --- | --- |
| **A definition is one select over declared inputs.** No hooks, macros, side effects, environment access or direct table reads. The one exception: the incremental hook `dp_since()`, an engine macro allowed only in accounting definitions that declare `accounting.incremental`, reads the definition's own event store, which the engine writes ([accounting at scale](design/accounting-at-scale.md)). | `engine/dpengine/guards.py` in `dpengine validate`; `engine/tests/test_guards.py` |
| **Only definition files in definition folders.** | File allowlist in `guards.py` |
| **Least privilege.** The build role reads only declared source schemas and writes only `dp_*` / `pr_*` schemas. | Not built (Snowflake spike) |
| **PR checks hold no secrets.** `pull_request`, never `pull_request_target`; read-only token. | `.github/workflows/pr-checks.yml`; GitHub settings in checks.md; review of `.github/` by CODEOWNERS |
| **One owner per change.** | `dpengine scope` (`make scope`); `engine/tests/test_scope.py` |

## 🌍 Public repository

| Principle | Enforced by |
| --- | --- |
| **Synthetic data only,** placeholder ids and account names. Never real patient-level data or credentials. | File allowlist (`data/synthetic/*.csv` only); large-file and private-key hooks; GitHub secret scanning with push protection; review |
| **Pinned tools.** Every build uses the versions in `requirements*.txt`. | The pipelines install from the requirements files; Dependabot proposes upgrades |

## 📚 Documentation

| Principle | Enforced by |
| --- | --- |
| **Every setting is documented, with the meaning and effect of each fixed value.** A new schema property, enum value, governance setting or contract column fails CI until its reference page explains it. | `engine/tests/test_docs.py` (schemas read from the engine; pages in `docs/reference/`) |
| **Docs render on GitHub.** Every relative link and anchor in `docs/`, `README.md` and `CONTRIBUTING.md` resolves; every Mermaid block names a diagram type and holds no `;`; every alert is one of GitHub's five, on a line of its own, starting a block. | `engine/tests/test_docs.py`; a full Mermaid parse is by hand (review) |
| **Plain language first, with a worked example from the seeds.** Concept pages open with a plain-English paragraph and use the synthetic patients in `seeds/expected/`. | Review only |
