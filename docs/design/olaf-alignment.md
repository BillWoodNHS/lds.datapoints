# Aligning with OLAF

**Status: proposed, building in stages.** Stage A (vocabulary and decisions) is done. Stages B to D
change the `meta.dp` schema and are breaking for authors.

The OneLondon Shared Analytics Framework (OLAF) gives every shared definition the same vocabulary:
layer, provenance, assurance level, approved use and a minimum record. This repository grew its own
words for some of these and has nothing for others. This plan brings the repository into line, so
that a phenotype built here can be described, assured and catalogued in OLAF's terms without
translation. [olaf-crosswalk.md](../olaf-crosswalk.md) is the glossary.

Decisions taken: R23 to R29 in [open-questions.md](../open-questions.md). Still open: OQ37 to OQ43.

## 1. Phenotypes and data points

What we have called a definition is a phenotype. Rows stay data points: a status row is a run of
data points stored as one period, and `dp_as_of_date` picks the data point for a date.

- Docs and generated pages say phenotype where they mean the rule. "Definition" stays for the model
  and YAML that encode it.
- No column, prefix or command is renamed. `definition_version` is in the envelope contract, and
  renaming it would break subscribers for no gain.

## 2. Constellation and composite phenotype

The type stays `constellation` (R23). The engine records each phenotype's OLAF layer, worked out
from its type: `phenotype` for status, measurement, relational and accounting; `composite_phenotype`
for constellation and convergence. Authors never write it. There is no `composite` alias: two names
for one thing is the confusion we are removing.

## 3. Provenance and ownership

`class` becomes `provenance: national | london | local`. In OLAF, provenance is the level of the NHS
at which a phenotype's specification is adopted (OQ43 asks Jack to confirm this reading). Wherever
it is shown, it is labelled "Provenance (OLAF): the level at which the specification is adopted".
It is not where the logic was first published: that is `citations` (section 7).

**Folders follow the owner, not the provenance.** Folders exist for access control: CODEOWNERS,
`dpengine scope` (one owner per change) and the rule that partners write only their own paths all
read the owner from the path. Provenance and owner are separate in OLAF (an ICB may implement a
national rule), so tying folders to provenance would need exceptions to those controls, and a change
of provenance would move files.

```
models/definitions/<owner>/<domain>/<id>/    lds/qof/qof_diabetes_gp/, nel/segmentation/...
seeds/value_sets/<owner>/<domain>/
status_groups/<owner>/
```

- `certified/` becomes `lds/`; `local/<icb>/` becomes `<icb>/`. Ids do not change: LDS-owned ids are
  `<domain>.<name>`, ICB-owned ids keep their `<icb>.` prefix.
- Which owners may hold which provenance is configuration in `governance/platform.yml`, checked by
  `validate`. To begin with: `london` is owned by `lds` (as R5 has it today); `national` may be
  owned by anyone; `local` is owned by an ICB.
- Rules that key on `class` today are really about ownership ("shared" means owned by `lds`):
  opt-outs only for ICB-owned phenotypes, R4 and R9 (who may end whose points), which value sets a
  phenotype may read, and `supersedes`. They move to the owner, unchanged in effect.
- `qof.*` and `pds.*` are national, owned by `lds` (R25), in `lds/qof/` and `lds/pds/`. The rest of
  today's certified phenotypes are london. OQ42 asks whether the QOF extensions that read SUS and
  CSDS are still national: a metadata question, not a folder one.
- OLAF's fourth provenance, draft, is the `draft` lifecycle state (R24). The registry shows OLAF's
  provenance label as `draft` while a version is in that state.
- Also changed: `scope.py` scope names (`owner:<id>`), `.github/CODEOWNERS`, `labeler.yml`, the
  issue and pull request templates, `azure-pipelines/prod-release.yml`, `governance/*.yml`,
  `value_sets.py`, `status_groups.py` and the scaffolder.
- Canonical column `definition_class` becomes `definition_provenance`; registry column `class`
  becomes `provenance`.

## 4. Lifecycle

`stage` becomes `lifecycle: draft | uat | released | retired` (R24).

| State | Built in | Notes |
| --- | --- | --- |
| `draft` | `dev` and PR checks only | Below `uat`. A place to share work in progress through the repository without building it on the platform |
| `uat` | UAT stream | Candidate for release |
| `released` | production and UAT | Replaces `local` and `certified`. One released version per id |
| `retired` | nowhere | Kept in the registry with its record; OLAF's release outcome "Retired" |

- A phenotype may read only inputs that are built where it is built: a `uat` phenotype needs `uat`
  or `released` inputs; a `released` one needs `released` inputs.
- `selectors.yml`: prod builds `released`; uat builds `uat` and `released`; `dev` builds everything
  except `retired`.
- Canonical column `definition_stage` becomes `definition_lifecycle`.
- **Minimum level to release (R26):** a setting in `governance/platform.yml`, off to begin with,
  sets the lowest assurance level each provenance needs before it can be `released`. The levels
  themselves are placeholders (OQ40). It lands in stage C, when there are levels to check.
- The quorum becomes release consent: who must agree before a phenotype goes live on the shared
  platform. It says nothing about clinical assurance (OQ41).

## 5. Assurance level

OLAF 1.2: level 1 Draft, 2 Published for reuse, 3 Approved for named use, 4 OneLondon Certified. A
level belongs to one version and one use, and where a phenotype is held never sets it.

An assurance record holds: version, use, level, approving authority, date, evidence links,
conditions, and for level 4 the ICBs that replicated it. Where the records live is OQ37:

| Option | For | Against |
| --- | --- | --- |
| `governance/assurance/<id>.yml`, owned in CODEOWNERS by the clinical review teams | An author cannot approve their own phenotype: separation of duties by file ownership | A second file per phenotype; approvals and SQL can drift apart |
| In `meta.dp` beside the definition | One file; easy to read | Approval rests on PR review discipline alone; CODEOWNERS cannot protect part of a file |
| An external register (the OneLondon catalogue), read in at build | One London-wide source of truth | Not built; needs an interface and availability guarantees |

Whichever is chosen, the checks are the same:

- an approval is tied to a version and a hash of the definition and its value sets. If either
  changes, `validate` warns and the effective level falls back to 1 until it is re-approved;
- level 2 needs a reviewer from a team other than the owner;
- level 3 needs an approving authority whose scope covers the owner, and evidence;
- level 4 needs the OneLondon authority and replication in at least two ICBs;
- **weakest input:** for each use, a constellation's or convergence's level is no higher than the
  lowest level of its inputs for that use. A higher declared level is an error;
- the registry and catalogue show each use with its level and authority.

The approving authorities and their scope are placeholders until OQ38 is decided. The aggregate
tolerance (within 2% or ±3 patients) is evidence linked from the record; a later
`dpengine compare` could check it.

## 6. Approved use

**A set, not a single choice.** OLAF ties a level to a use, so a phenotype can hold several
approvals at once, each with its own level, evidence and conditions. For example, OLAF 1.2's QOF
hypertension register is approved for direct care at level 3; the same version could hold planning
and analysis at level 3 on aggregate evidence alone. Exploratory use is implied for every phenotype.

| Use | Evidence (OLAF 1.2, table 3) | Levels |
| --- | --- | --- |
| `exploratory` | Documented purpose and source, peer review, automated and plausibility checks | any; levels 1 and 2 are exploratory only |
| `planning_and_analysis` | As above, plus an aggregate comparison with an independent source within the agreed threshold | 3 and 4 |
| `direct_care` | As above, plus independent technical QA, external validation, patient-level checks where required, clinical safety and IG sign-off | 3 and 4 |

- The engine does not refuse `direct_care` (R27). OLAF is clear that approving a definition for
  direct care does not approve any product built on it: that stays with the organisation's own
  clinical safety officer.
- The list of uses lives in governance configuration, not the engine, so a new use needs no engine
  change. `case_finding` is a candidate (OQ39): OLAF has no separate value for it, and it may belong
  under direct care, since it identifies individuals for intervention.
- Each subscription may declare the uses it is permitted. Presented views can then filter on
  approved use behind a setting, off to begin with. The registry always shows approved use.

## 7. Minimum record

OLAF 1 section 9 lists what every reusable asset records, at any assurance level. The fields a
phenotype must fill grow with its level: level 1 needs id, name, type, owner and purpose; level 3
and above needs everything.

| Section 9 item | Today | Planned |
| --- | --- | --- |
| Identifier, name, type | `id`, `type` | add `name`; `olaf_layer` from the type |
| Purpose, intended users, scope | `description` | `purpose`, `intended_users`, `scope` |
| Authoring organisation and owner | `owner` (a team id) | add `contact_role`: a team or role, never a person's email, because the repository is public |
| Terminology Server ids and versions | `terminology` pins interim value sets | add `server_id` and `version` per value set, once the Terminology Server is a source (OQ29) |
| GitHub release or commit | none | a `dp_release` table written by the release pipeline (stamping at generate time would break `generate --check`) |
| Review records and tests | none | the assurance records, plus the tests on the model, listed by the engine |
| Assurance status and approving authority | none | section 5 |
| Limitations and local variants | none | `limitations`; `variant_of` |
| Effective date, review date, change history | `supersedes`, CHANGELOG | add `effective_from`, `review_by` (a warning when past, never a failure) |
| Licensing | none | `licence`, defaulting from `governance/platform.yml` (OQ38) |

Output: a catalogue page per phenotype, the record in the registry, and
`dpengine export-record --format json` for a OneLondon phenotype library.

### Citations and fidelity

OLAF asks for a "documented source" at every level but has no field for it, and its provenance is
an adoption level, not a source. A phenotype built from an NHS England specification, an OpenSAFELY
code list, an HDR UK Phenotype Library entry or a published paper records each source as a
citation. This is a proposal to take back to OLAF (OQ43).

```yaml
citations:
  - publisher: academic          # nhs_england, nice, ukhsa, opensafely, hdruk_phenotype_library, academic, other
    citation: "https://doi.org/10.xxxx/placeholder"
    version: "published 2016"
    fidelity: adapted
    modifications: "OLIDS codes in place of Read v2; lookback 24 months, not 12"
    licence: "CC BY 4.0"
```

| `fidelity` | Meaning | `modifications` |
| --- | --- | --- |
| `as_published` | Same logic and code lists; only table and column names translated | not needed |
| `equivalent` | Changed only to fit our data (for example Read v2 codes mapped to SNOMED), meant to find the same patients | required |
| `adapted` | Deliberate changes to the logic: lookback, thresholds, population | required |
| `inspired_by` | Uses the idea; the logic is substantially different | required |

- Fidelity is set per citation: a phenotype may take a code list as published and adapt its logic
  from a paper.
- `modifications` is free text. A structured list of kinds of modification waits until real cases
  show which kinds recur; adding one later breaks nothing.
- `equivalent` is a claim that can be tested: reproducing the published counts on our data is
  assurance evidence for it. Fidelity says how close the logic is to the source; the assurance
  level says how far the result can be trusted.
- Publisher kinds and fidelity values are configuration, listed in `docs/placeholders.md` until
  agreed.
- `citations` sits apart from `provenance` (the adoption level) and `lineage_evidence` (the
  source records behind each row).

## Stages

| Stage | Content | Breaking? |
| --- | --- | --- |
| **A** (done) | Crosswalk, this plan, decisions and open questions, catalogue wording and OLAF layer | no |
| **B** | Provenance and lifecycle: schema, folders by owner, a migration command, scope, CODEOWNERS, pipelines, registry, canonical and presented columns. Work list below | yes: schema, folders, two canonical and presented columns |
| **C** | Assurance and approved use: records (after OQ37), the weakest-input rule, registry columns, filtering by use and the minimum level to release, each behind a setting. Worked example: the NEL segmentation constellation capped by an input | adds required governance |
| **D** | Minimum record: schema fields including citations, required fields by level, catalogue pages, JSON export | tightens the schema |

Each stage brings its tests first, a CHANGELOG entry that names what breaks, the authoring guide and
principles brought up to date, and passes `make ci` and `make scope`.

## Stage B: work list

Nothing has been deployed to Snowflake (the targets are untested placeholders), so renaming
columns and moving folders breaks no running consumer. The cost falls on open branches, which the
migration command handles.

### What changes

| Today | Stage B |
| --- | --- |
| `meta.dp.class: certified \| local` | `meta.dp.provenance: national \| london \| local` |
| `meta.dp.stage: uat \| local \| certified \| deprecated` | `meta.dp.lifecycle: draft \| uat \| released \| retired` |
| `models/definitions/certified/<domain>/`, `local/<icb>/<domain>/` | `models/definitions/lds/<domain>/`, `<icb>/<domain>/` |
| `seeds/value_sets/certified/`, `local/<icb>/` and `class` in `meta.value_set` | `seeds/value_sets/lds/`, `<icb>/` and `provenance` (a value set is an OLAF cluster, which has provenance) |
| `status_groups/certified/`, `local/<icb>/` and `class` | `status_groups/lds/`, `<icb>/`; `class` removed (a status group is engine configuration, not an OLAF asset; the owner says all it said) |
| Registry `class`, `stage` | `provenance`, `lifecycle`, plus `olaf_layer` |
| Canonical and presented `definition_class`, `definition_stage` | `definition_provenance`, `definition_lifecycle` |
| Rules keyed on class: opt-outs, `ended_by` (R4, R9), value sets and status groups a phenotype may use, `supersedes`, the death point, dbt `group: icb_<owner>` | Keyed on owner: "shared" means owned by `lds`. Same effect |
| `governance/quorum.yml` keys `certify_new_definition`, `change_existing_certified_rule`, `local_definition` | `release_shared_phenotype`, `change_shared_phenotype`, `icb_phenotype`. Same rules (OQ41 still open) |
| `dpengine scope` scopes `certified`, `local:<icb>` | `owner:lds`, `owner:<icb>`. Same combinations allowed |

### Engine (`engine/dpengine/`)

- `dp_meta.schema.json`: `provenance` and `lifecycle` replace `class` and `stage`. A definition
  still using the old keys gets an error that names `dpengine migrate-olaf`.
- `registry.py`: `Definition.provenance`, `.lifecycle`, `.is_shared` (owner `lds`);
  `RELEASED = ("released",)` replaces `ACTIVE_STAGES`; `olaf_provenance` shows `draft` for a draft.
- `validate.py`: path checks from the owner; provenance allowed for the owner, from
  `governance/platform.yml`; one released version per id; a phenotype reads only inputs built where
  it is built (`uat` needs `uat` or `released`; `released` needs `released`; `draft` may read
  anything that is not retired); the class-keyed rules above move to the owner.
- `generate.py`: canonical unions take `released` (prod) and `uat` plus `released` (uat); `draft`
  is in no union, so neither stream builds it; registry and catalogue columns.
- `value_sets.py`, `status_groups.py`, `scope.py`, `scaffold.py` (`--provenance`, new folders,
  `lifecycle: draft` by default), `cli.py` (`list` columns).
- New `dpengine migrate-olaf`: moves folders with `git mv` and rewrites the keys. It stays for one
  release so that open branches can migrate themselves, then is removed.

### dbt, governance and CI

- `macros/dp_schema.sql` routes on `lifecycle` (`uat` to `<schema>_uat`); `macros/dp_present.sql`
  presents the renamed columns.
- `tests/test_certified_cannot_be_hidden_by_optout.sql` becomes `test_shared_cannot_be_hidden_by_optout.sql`.
- `governance/platform.yml` gains the owner and provenance rules; `quorum.yml` keys renamed;
  comments in `subscriptions/sel.yml`.
- `.github/CODEOWNERS`, `labeler.yml`, the issue and pull request templates;
  `azure-pipelines/prod-release.yml` comments; `selectors.yml` comments (streams still select
  through the canonical unions).

### Tests and worked examples

Tests first, in `engine/tests/`: the old keys rejected with the migration hint; owner and provenance
rules; a draft phenotype in no canonical union; a `uat` constellation rejected with a draft input;
`migrate-olaf` on a copy of the repository reproduces the migrated tree; scope with the new paths.
The expected-results seeds do not change: the same phenotypes build with the same rows.

### Docs

Authoring guide, principles, checks, the CLAUDE.md files, `seeds/value_sets/README.md`,
`docs/design/README.md` (where the repository differs from the design records), the crosswalk
("certified in older records"), CHANGELOG marked **breaking**.

### Order of commits

1. Engine, tests and the migration command (CI fails until 2 is applied, so they go in one pull
   request).
2. `dpengine migrate-olaf` run on the repository, then `make generate`: renames and key changes
   only, reviewable with `git diff -M`.
3. dbt, governance, CI files and docs.
