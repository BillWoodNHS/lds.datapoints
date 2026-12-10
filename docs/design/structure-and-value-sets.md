# Data Points: Repository structure and value sets (proposal v0.1)

> [!WARNING]
> **Superseded in part (2026-12-10).** Adopted and built; the text below is unchanged. Superseded:
> section 1 (certified and local ids and folders: folders now follow the owner, `lds/` and `<org>/`,
> R28); section 2 (certification: "certified" is now OLAF assurance level 4, separate from
> adoption, which is a new LDS-owned phenotype that `supersedes`); section 4.1 (value set metadata
> carries `provenance`, not `class`, R30). Current behaviour: [value set reference](../reference/value-set.md),
> [glossary](../glossary.md).

Dec 4, 2026. Status: **adopted** (R19, 2026-12-04). Sections 1 to 4 are built; the value set files sit in `seeds/value_sets/` (see design/README.md). Folds in the owner's answers:

- A definition does **not** keep its id when it is certified.
- The list of domains should **not** be fixed.
- Value sets must be both certified and local. A separate dbt project for ontologies, with the
  Guy's and St Thomas' AI centre, will make value sets a source later. Until then an interim
  approach must be maintainable and easy to replace.

## 1. Ids and folders

| | Certified | Local |
| --- | --- | --- |
| Id | `<domain>.<concept>[.<qualifier>]`, e.g. `renal.ckd_stage.gp` | `<icb>.<domain>.<concept>[.<qualifier>]`, e.g. `nel.urgent_care.diabetes_frequent_ae` |
| Folder | `models/definitions/certified/<domain>/<model>/` | `models/definitions/local/<icb>/<domain>/<model>/` |
| Model name | id with dots as underscores, `_vN` above version 1 (unchanged) | same |

- Domains are **open**: any snake_case name, chosen by the author. To stop near-duplicates (`renal`
  and `kidney`) creeping in:
  - `dpengine generate` writes a catalogue (`docs/catalogue.md`) of domains and their definitions;
  - `dpengine scope` reports when a change introduces a new domain, so the reviewer sees it.
  It is a warning, not a failure.
- New validator checks: the folder matches the id (domain, and owner for local definitions); the
  model folder name equals the model name; a local id starts with its owner.
- The worked example `nel.diabetes_frequent_ae` gains a domain, as `nel.<domain>.diabetes_frequent_ae`.

## 2. Certification creates a new definition

Because the id changes, certification is not a stage change on the local definition. It is:

1. A **new certified definition**, with its own id, in `certified/<domain>/`, declaring
   `supersedes: [nel.urgent_care.diabetes_frequent_ae]`.
2. The **local definition moved to `stage: deprecated`**, which keeps building through its notice
   period (open-questions.md OQ14), so consumers can move across.
3. An **old-against-new comparison** between the local and certified definitions, which is the
   comparison report's first use.

The validator checks that every `supersedes` id exists and is local. It also warns when an active
definition (an `ended_by`, an `inputs` entry or a convergence component) still refers to a
deprecated id. The registry records the link both ways, so the catalogue and the PMI can show
what replaced what. `dpengine scope` already allows local plus certified files in one change.

## 3. Where other files live

| What | Where | Owner |
| --- | --- | --- |
| Status groups ([status-endings.md](status-endings.md)) | `status_groups/certified/<group id>.yml`, `status_groups/local/<icb>/<group id>.yml` | as definitions |
| Value sets (section 4) | `value_sets/certified/<domain>/`, `value_sets/local/<icb>/` | as definitions |
| Generated convergence SQL | moves from definition folders to `models/generated/convergence/`, so definition folders hold only hand-written files | engine |
| Per-definition notes | optional `README.md` in the definition folder (allowed by the guards) | author |

`engine/dpengine/scope.py` and `.github/CODEOWNERS` gain the same ownership rules for the new
folders.

## 4. Value sets: interim approach

**Aim:** authors and definitions are written as they will be once the ontology project supplies
value sets as a source, so the switch changes one generated model and nothing else.

### 4.1 Files

```text
value_sets/
  certified/<domain>/<value set id>.csv     # codes
  certified/<domain>/<value set id>.yml     # metadata
  local/<icb>/<domain>/<value set id>.csv
  local/<icb>/<domain>/<value set id>.yml
```

```yaml
# value_sets/certified/qof/qof.diabetes_dx.yml
id: qof.diabetes_dx
class: certified
owner: lds
code_system: snomed          # snomed | icd10 | opcs4 | dmd | local
versions:                    # a version is immutable once an active definition pins it
  - {version: "49", source: "QOF business rules v49, cluster DM_COD"}
  - {version: "50", source: "QOF business rules v50, cluster DM_COD"}
```

```text
value_set_version,code
49,44054006
49,73211009
50,44054006
...
```

### 4.2 How definitions use them

- `meta.dp.terminology` pins a value set and version:
  `terminology: [{value_set: qof.diabetes_dx, version: "50"}]`.
- The SQL uses a platform macro, never a table name:
  `inner join {{ dp_value_set('qof.diabetes_dx') }} as vs on vs.code = o.snomed_code`. The macro
  resolves the pinned version from the manifest, so moving a pin is a one-line, audited YAML change,
  as the requirements ask.
- The validator checks:
  - every `dp_value_set()` call is declared in `terminology`, and the reverse;
  - every pinned version exists;
  - a certified definition uses only certified value sets;
  - a version already pinned by an active definition is not edited (compared against the base
    branch).

### 4.3 Build

- dbt loads the CSVs as seeds (`seed-paths` gains `value_sets`).
- `dpengine generate` writes one model, `dp_value_sets`, unioning them into the shape agreed with
  the ontology project: `value_set_id, value_set_version, code_system, code`.
- The synthetic `reference.value_sets` source and the inline `value_set = 'qof_diabetes'` filters in
  the worked examples are replaced.

### 4.4 The switch to the ontology project

When the ontology project is ready as a source, `dp_value_sets` is regenerated as a select from
`source('ontology', ...)`. During migration it is a union of that source and the seeds not yet moved
across. Definitions, pins and the macro do not change. **Agree the interface (columns, id format,
versioning) with the ontology project now**, so the interim files already match it (OQ29).

### 4.5 Limits to settle

- **Licensing in a public repository:** SNOMED CT and dm+d content is licensed. Code lists are
  widely published, but check with IG before committing descriptions; the proposal stores codes
  only (OQ28).
- **Size:** large reference sets (dm+d product lists) may exceed the 500 KB file limit. Either raise
  the limit for `value_sets/` only, or keep those value sets for the ontology project (OQ28).

## 5. Decisions needed

| # | Decision | Proposed default |
| --- | --- | --- |
| 1 | Id and folder scheme in section 1, with open domains, a generated catalogue and a new-domain warning | Yes |
| 2 | Certification as a new definition with `supersedes`, the local one deprecated with notice | Yes |
| 3 | Status groups, value sets and generated convergence SQL in the folders in section 3 | Yes |
| 4 | Interim value sets as seeds behind `dp_value_set()` and a generated `dp_value_sets` model | Yes |
| 5 | Interface with the ontology project | To agree with the Guy's and St Thomas' AI centre |
