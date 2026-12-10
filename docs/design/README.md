# Design documents

The design intent for Data Points, as agreed so far. They are records of decisions: change them only
when a decision changes, and say so in `CHANGELOG.md`.

| Document | What it holds |
| --- | --- |
| [requirements.md](requirements.md) | What the service must do: types, envelope, time semantics, entitlement, lineage, PMI, open decisions |
| [architecture.md](architecture.md) | How it is built and governed: repo layout, manifest, layers, partner workflow, review tiers, security |
| [briefing.md](briefing.md) | Hand-over for agents and new engineers: settled decisions, repo map, rules, worked example |
| [status-endings.md](status-endings.md) | **Adopted, built in v0 (R22):** how statuses end: contesting, progression, regression, expiry, death and departure, and their order relative to convergence, with smoking and CKD scenarios |
| [olaf-alignment.md](olaf-alignment.md) | **Proposed, building in stages (R23 to R27):** OLAF's vocabulary: phenotypes, provenance, lifecycle, assurance level, approved use and the minimum record |
| [structure-and-value-sets.md](structure-and-value-sets.md) | **Adopted (R19, R21), built:** ids, folders and domains, certification as a new definition, and interim value sets ahead of the ontology project |

**The repository is the source of truth for what is built.** Where it differs from these documents:

| Topic | Design documents | Repository |
| --- | --- | --- |
| Versions | `meta.dp.versions:` list per definition | One model per phenotype version: `meta.dp.version` and `meta.dp.lifecycle` (draft, uat, released, retired), model name suffixed `_vN` above 1 |
| Engine | `lds.core.engine` as a git submodule | `dpengine`, a package in `engine/` in this repository. It will not move into `lds.core.engine`; it may become its own repository later |
| Deployment | GitHub Actions release workflow with chained sign-off environments | Azure DevOps pipelines first (`azure-pipelines/`); GitHub Actions runs only the Snowflake-free PR checks |
| Team names | `dp-lds-engineering`, `dp-icb-<name>`, `dp-certification-board` | Placeholders `lds-datapoints-*` in `.github/CODEOWNERS`, not yet connected to real teams (`docs/placeholders.md`) |
| Required checks | `lint`, `manifest-schema`, `file-allowlist`, `dbt-parse-compare`, `generated-fresh`, `pr-build`, `lineage-check`, `changelog`, ... | Grouped into the jobs in `docs/checks.md`; `partner-quorum`, `comparison-report` and `lineage-check` are not built yet |
| Folders | `certified/<domain>/<id>/`, `local/<icb>/<id>/`; convergence `.sql` beside its YAML; example id `nel.diabetes_frequent_ae` | Folders follow the owner (R28): `lds/<domain>/<id>/`, `<icb>/<domain>/<id>/`; `class` is now the OLAF `provenance` (olaf-alignment.md); convergence SQL is generated into `models/generated/convergence/`; the example is `nel.segmentation.diabetes_frequent_ae` (structure-and-value-sets.md) |
| Value set files | `value_sets/` at the root; metadata in a free-form YAML (`id`, `class`, `owner`, `code_system`, `versions`) | `seeds/value_sets/`, so dbt config applies to it as a seed folder; the metadata sits in a dbt seed properties file under `config.meta.value_set`, checked strictly. Files are named `vs_<id with underscores>` |
| New ICB phenotype | May enter at stage `local` directly | Starts at `lifecycle: draft` (scaffold default); any lifecycle is allowed |
| Owners and subscribers | Subscribers are ICBs, and an ICB owns its local definitions; dbt group `icb_<icb>` | Owners are partner organisations (`governance/organisations.yml`, R33, R34): ICBs, providers and others; dbt group `org_<id>`. Subscribers are the organisations that receive data: the ICBs, and GSTT with SEL's cut (R35) |
| Opt-outs (briefing rule 8, settled) | Only another subscriber's local definition; certified ones cannot be excluded | A subscriber may opt out of any phenotype visible to it, shared ones included; an opt-out hides only that phenotype's rows (R37, R40: the owner reversed their own settled decision) |
| Status group files | `status_groups/certified/<group id>.yml`, one file per group (status-endings.md) | One file per group version, `status_groups/<owner>/<group id>/v<N>.yml`; a definition pins `group_version` (olaf-alignment.md, stage E) |
| Key remap | The core pseudonym is remapped per subscriber | Remapped per key set (R39): every subscriber shares one set to begin with; a subscriber moved to its own set receives its own keys |
