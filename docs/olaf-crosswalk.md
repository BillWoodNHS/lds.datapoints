# OLAF crosswalk

How this repository's terms map to the OneLondon Shared Analytics Framework (OLAF 0, OLAF 1 and
OLAF 1.2, "Assurance"). The repository is moving to OLAF's vocabulary in stages
([design/olaf-alignment.md](design/olaf-alignment.md)). This page says what each term means
**today** and what it becomes.

## 🧩 Phenotypes and data points

OLAF has five layers: concept, cluster (a value set), phenotype (the rule), composite phenotype
(a rule over other phenotypes) and product. Its **data point** is the value of a phenotype for one
person on one date.

In this repository:

- what we have called a **definition** (a model plus its `meta.dp` block) is a **phenotype**. Its
  model and YAML are the phenotype's definition.
- each row the phenotype produces is **data points** in OLAF's sense. A measurement row is one data
  point. A status row is a run of data points with the same value, stored as one period from
  `presumed_start` to `presumed_end`: the data point on a given date is the period that covers it.
  `dp_as_of_date` asks for exactly that.
- so row-level names stay as they are: `data_point_id`, `data_point_key`, the `dp_` prefixes,
  `meta.dp` and the repository's name.
- a **value set** (`seeds/value_sets/`, `dp_value_set()`) is OLAF's **cluster**. The Terminology
  Server will hold them in time (OQ29).

## 🧱 Types and layers

| Type here | OLAF layer | Notes |
| --- | --- | --- |
| `status`, `measurement`, `relational`, `accounting` | phenotype | |
| `constellation` | composite phenotype | The name stays: different concepts combined, like stars seen as one figure |
| `convergence` | composite phenotype (multi-source) | One concept combined across sources. OLAF's rule that a composite is no higher than its weakest input applies |

OLAF has no layer for the relational and accounting shapes, or for reusable building blocks. These
are proposals to take back to OLAF, not gaps to close here.

## 🔖 Labels on every phenotype

OLAF gives every asset four labels: layer, provenance, assurance level and approved use. It keeps
them apart: where an asset is held does not set its level.

| OLAF label | Before | Now |
| --- | --- | --- |
| Layer | none | `olaf_layer` in the registry and catalogue, worked out from `type` |
| Provenance: national, London, local, draft | `class: certified \| local` and the `certified/` folder | `provenance: national \| london \| local`: the level of the body responsible for the definition (our reading, OQ43). OLAF's "draft" provenance is `lifecycle: draft` (R24). Folders follow the owner instead (R28) |
| Assurance level: 1 Draft, 2 Published for reuse, 3 Approved for named use, 4 OneLondon Certified | none | Records by approving authority in `governance/assurance/<authority>/` (R31, R32), tied to the logic by a hash; weakest input applies; `dp_assurance` and the catalogue show them. No record: level 1 |
| Approved use: exploratory only, planning and analysis, direct care | none | A set of uses, each approval with its own level, evidence and conditions; uses and the level each needs in `governance/platform.yml` (OQ39). Each subscriber may list the uses it is permitted; presented views filter on them when `filter_presented_by_use` is on (off to begin with) |

The lifecycle of a phenotype version is separate again:

| Before: `stage` | Now: `lifecycle` | Built in |
| --- | --- | --- |
| none | `draft` | dev and PR checks only (R24) |
| `uat` | `uat` | the UAT stream |
| `local`, `certified` | `released` | production |
| `deprecated` | `retired` | nowhere, still listed in the registry; nothing built may read it |

## 🔀 Three words about origin

| Field | What it records |
| --- | --- |
| `provenance` (OLAF) | The level of the body responsible for the definition: national (prescribed), london (defined across London) or local (defined by one organisation) |
| `definition_authority` | The responsible body itself, for example `nhs_england`; defaults to the owner |
| `citations` (R29; a proposal to OLAF, OQ43) | Published work the logic comes from, with `fidelity` (how faithful we are to it) and `modifications` (what we changed) |
| `lineage_evidence` | The source records behind each row |

Provenance is not ownership either. The `owner` is responsible for the implementation (the code)
and sets the folder; provenance is about responsibility for the definition. An ICB may own a
phenotype of national provenance. OLAF defines provenance as "where the definition comes from"; we
read it as the level of the body responsible for the definition, and OQ43 asks Jack to confirm that
reading and the other points that follow from it.

## 📜 "Certified" in older records

Before stage B, **certified** in this repository meant owned and maintained by LDS for every
subscriber (`class: certified`, now `owner: lds`). It is not OLAF's level 4, OneLondon Certified.
Resolved decisions R4, R5, R16 and R19 use the word in that older sense: read it as "LDS-owned". The quorum in `governance/quorum.yml` is consent to
release a phenotype on the shared platform. It is not clinical assurance (OQ41).

## 📝 Minimum record

OLAF 1 section 9 lists what every reusable asset records, at any level. Where each item lives,
and which fields each assurance level requires (`governance/platform.yml` `minimum_record`), is in
[design/olaf-alignment.md](design/olaf-alignment.md#7-minimum-record). OLAF's "scope" is our
`coverage`, because `scope` already names what an approval covers. Each phenotype's record is a
generated page, `docs/phenotypes/<id>.md`, and `dpengine export-record` gives it as JSON.
