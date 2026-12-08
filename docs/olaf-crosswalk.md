# OLAF crosswalk

How this repository's terms map to the OneLondon Shared Analytics Framework (OLAF 0, OLAF 1 and
OLAF 1.2, "Assurance"). The repository is moving to OLAF's vocabulary in stages
([design/olaf-alignment.md](design/olaf-alignment.md)). This page says what each term means
**today** and what it becomes.

## Phenotypes and data points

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

## Types and layers

| Type here | OLAF layer | Notes |
| --- | --- | --- |
| `status`, `measurement`, `relational`, `accounting` | phenotype | |
| `constellation` | composite phenotype | The name stays: different concepts combined, like stars seen as one figure |
| `convergence` | composite phenotype (multi-source) | One concept combined across sources. OLAF's rule that a composite is no higher than its weakest input applies |

OLAF has no layer for the relational and accounting shapes, or for reusable building blocks. These
are proposals to take back to OLAF, not gaps to close here.

## Labels on every phenotype

OLAF gives every asset four labels: layer, provenance, assurance level and approved use. It keeps
them apart: where an asset is held does not set its level.

| OLAF label | Today | Becomes |
| --- | --- | --- |
| Layer | worked out from `type` | `olaf_layer` in the registry and catalogue |
| Provenance: national, London, local, draft | `class: certified \| local` and the `certified/` folder | `provenance: national \| london \| local`. OLAF's "draft" provenance is `lifecycle: draft` (R24) |
| Assurance level: 1 Draft, 2 Published for reuse, 3 Approved for named use, 4 OneLondon Certified | none | Assurance records, one per approved use (OQ37) |
| Approved use: exploratory only, planning and analysis, direct care | none | A set of uses, each with its own level, evidence and conditions (OQ39) |

The lifecycle of a phenotype version is separate again:

| Today: `stage` | Becomes: `lifecycle` | Built in |
| --- | --- | --- |
| none | `draft` | dev and PR checks only (R24) |
| `uat` | `uat` | the UAT stream |
| `local`, `certified` | `released` | production |
| `deprecated` | `retired` | nowhere, still listed in the registry |

## "Certified" in older records

Until the change lands, **certified** in this repository means London-owned and maintained by LDS
(`class: certified`). It is not OLAF's level 4, OneLondon Certified. Resolved decisions R4, R5, R16
and R19 use the word in that older sense. The quorum in `governance/quorum.yml` is consent to
release a phenotype on the shared platform. It is not clinical assurance (OQ41).

## Minimum record

OLAF 1 section 9 lists what every reusable asset records, at any level. Where each item lives,
today and planned, is in [design/olaf-alignment.md](design/olaf-alignment.md#7-minimum-record).
