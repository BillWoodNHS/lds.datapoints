# Reference: a value set

A value set is a list of codes ("every SNOMED code for a diabetes diagnosis") that phenotypes read
with `{{ dp_value_set('<id>') }}`. OLAF calls it a **cluster**. Value sets live here as dbt seeds
until the ontology project supplies them as a source; definitions will not change when it does
(`docs/design/structure-and-value-sets.md`, section 4).

**Files:** two per value set, in `seeds/value_sets/<owner>/<domain>/`:

- `vs_<id with underscores>.csv`: the codes, two columns, `value_set_version,code`, one row per code
  per version. Codes only: no descriptions (licensing, OQ28).
- `vs_<id with underscores>.yml`: the metadata below, as a dbt seed properties file.

```yaml
version: 2
seeds:
  - name: vs_qof_diabetes_dx          # vs_ + the id with dots as underscores; the file has the same name
    description: "Diabetes diagnosis codes."
    config:
      meta:
        value_set:
          id: qof.diabetes_dx
          provenance: national
          definition_authority: nhs_england
          owner: lds
          code_system: snomed
          versions:
            - {version: "1", source: "QOF business rules v49, cluster DM_COD"}
```

Nothing else may sit in the file. `dpengine validate` checks every setting (in
`engine/dpengine/value_sets.py`); `engine/tests/test_docs.py` fails if a setting or a fixed value is
missing from this page.

## `id`

The value set's identifier, dotted snake_case (`qof.diabetes_dx`). Required. Phenotypes name it in
`dp_value_set()` and in `meta.dp.terminology`.

## `owner`

The partner organisation that maintains the list (`lds` or an organisation id). Required. Sets the
folder. Who may use it follows from it: an LDS-owned value set may be used by every phenotype; a
partner organisation's only by that organisation's phenotypes. LDS-owned phenotypes use only
LDS-owned value sets.

## `provenance`

OLAF's provenance: the level of the body responsible for the list. Required. It must match the kind
of the definition authority, as for phenotypes ([definition reference](definition.md#provenance)).

| Value | Meaning | Effect |
| --- | --- | --- |
| `national` | A nationally prescribed list: a QOF cluster, a national code set. | The definition authority must be a national body. |
| `london` | Agreed across London by LDS or OneLondon. | The definition authority must be `lds` or a regional body. |
| `local` | One organisation's own list. | The definition authority must be another kind of organisation. |

## `definition_authority`

The organisation responsible for the list, when that is not the owner (`nhs_england` for the QOF
clusters). Optional; defaults to the owner.

## `code_system`

The terminology the codes belong to. Required. It is carried as `code_system` in the generated
`dp_value_sets` table; the build does not filter by it, so a phenotype must compare the codes with a
source column of the same terminology.

| Value | Meaning |
| --- | --- |
| `snomed` | SNOMED CT concept ids: GP records (OLIDS observations). |
| `icd10` | ICD-10 diagnosis codes: hospital records (SUS). |
| `opcs4` | OPCS-4 procedure codes: hospital records. |
| `dmd` | Dictionary of medicines and devices codes: prescribing. |
| `local` | A code list of LDS's own, for sources with no national terminology. |

## `versions`

Every version of the list, each `{version, source}`. Required, at least one, each version once.

- `version`: a string of letters, digits, `.`, `_` or `-` ("1", "2026-04"). The CSV's
  `value_set_version` column uses the same strings.
- `source`: where this version came from (a publication and its version, or "synthetic example").

A phenotype pins one version in `meta.dp.terminology`, and `dp_value_set()` returns only that
version's codes. A version pinned by a released or approved phenotype never changes: the freeze
compares the codes of every pinned version with main ([change control](../concepts/change-control.md)).
To change the list, add a version (new rows in the CSV and a new entry here), then make new versions
of the phenotypes that should use it.

## `description`

Free text: what the list identifies. Optional. Sits beside `id` inside `value_set`, or on the seed
itself.
