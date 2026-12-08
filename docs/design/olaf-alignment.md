# Aligning with OLAF

**Status: proposed, building in stages.** Stage A (vocabulary and decisions) is done. Stages B to D
change the `meta.dp` schema and are breaking for authors.

The OneLondon Shared Analytics Framework (OLAF) gives every shared definition the same vocabulary:
layer, provenance, assurance level, approved use and a minimum record. This repository grew its own
words for some of these and has nothing for others. This plan brings the repository into line, so
that a phenotype built here can be described, assured and catalogued in OLAF's terms without
translation. [olaf-crosswalk.md](../olaf-crosswalk.md) is the glossary.

Decisions taken: R23 to R27 in [open-questions.md](../open-questions.md). Still open: OQ37 to OQ42.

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

## 3. Provenance

`class` becomes `provenance: national | london | local`.

- Folders: `models/definitions/certified/` becomes `london/`, and a new `national/` holds phenotypes
  that implement national rules. The same split applies under `seeds/value_sets/` and
  `status_groups/`. `local/<icb>/` stays.
- `qof.*` and `pds.*` are national, owned by `lds` (R25). The rest of today's certified phenotypes
  are london. OQ42 asks whether the QOF extensions that read SUS and CSDS are still national.
- OLAF's fourth provenance, draft, is the `draft` lifecycle state (R24). The registry shows OLAF's
  provenance label as `draft` while a version is in that state.
- Owners: national and london belong to `lds`; local belongs to the ICB, as today.
- Also changed: `scope.py` owner rules, `.github/CODEOWNERS`, `labeler.yml`, the issue and pull
  request templates, `azure-pipelines/prod-release.yml`, `governance/*.yml`, `value_sets.py`,
  `status_groups.py` and the scaffolder.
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
  themselves are placeholders (OQ40).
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

## Stages

| Stage | Content | Breaking? |
| --- | --- | --- |
| **A** (done) | Crosswalk, this plan, decisions and open questions, catalogue wording and OLAF layer | no |
| **B** | Provenance and lifecycle: schema, folder moves, a one-off migration, scope, CODEOWNERS, pipelines, selectors, registry and canonical columns, the minimum-level switch (off) | yes: schema, folders, two canonical columns |
| **C** | Assurance and approved use: records (after OQ37), the weakest-input rule, registry columns, filtering by use behind a setting. Worked example: the NEL segmentation constellation capped by an input | adds required governance |
| **D** | Minimum record: schema fields, required fields by level, catalogue pages, JSON export | tightens the schema |

Each stage brings its tests first, a CHANGELOG entry that names what breaks, the authoring guide and
principles brought up to date, and passes `make ci` and `make scope`.
