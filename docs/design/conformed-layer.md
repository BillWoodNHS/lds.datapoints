# The conformed layer: what this repository reads from OLIDS (stage G2)

**Status: adopted, December 2026 (R79, R80; R64 and R65 amended).** Stage G2 was to rename our
synthetic OLIDS sources to OLIDS's real names. Reading the OLIDS schema showed that a rename is not
enough: OLIDS holds each record's code as the source system's concept, and leaves mapping to SNOMED
to the consumer. Mapping, the clinical date rule (R64), the patient key (R65) and the filtering of
deleted and test records are work every consumer of OLIDS needs, not only this repository. So they
belong in a **conformed layer**, its own project
([`BillWoodNHS/lds.conformed`](https://github.com/BillWoodNHS/lds.conformed), private for now), and this
repository reads that layer's output. Its `docs/contract.md` is the contract; section 4 below is
what this repository needs from it.

**Source.** The OLIDS schema documentation, `NHSISL/LondonDataService.docs`,
`OLIDS/Documentation/Schema/` (read 12 December 2026).

## 1. What OLIDS holds

| What we assumed (from WNL's models) | What the OLIDS schema says |
| --- | --- |
| `OBSERVATION.MAPPED_CONCEPT_CODE`, a SNOMED code | No code column. `OBSERVATION_SOURCE_CONCEPT_ID` points at `CONCEPT` (`CODE`, `SYSTEM`): the source system's code (EMIS, CTV3, SNOMED). "Mapping can then be applied locally on demand by the consumer", through `CONCEPT_MAP` (`SOURCE_CONCEPT_ID` to `TARGET_CONCEPT_ID`, with `EQUIVALENCE`, `EQUIVALENCE_RANK`, `IS_PRIMARY`). `MAPPED_CONCEPT_CODE` is WNL's own derived column. |
| `RESULT_UNIT_CODE`, `RESULT_UNIT_DISPLAY` | `RESULT_VALUE_UNITS_SOURCE_CONCEPT_ID`, a concept like the code |
| `sk_patient_id` on the person record, being added (R65) | `PATIENT.SK_PATIENT_ID`, in the pseudonymised view only. `PERSON` holds hashed NHS numbers. `NATIONAL_DATA_OPT_OUT` is keyed by `SK_PATIENT_ID` too |
| `LDS_TRANSFORM_DATETIME` as load metadata (OQ77) | Also `SOURCE_EXTRACTION_DATE`: when the record was acquired or supplied to LDS |
| A full GP date of birth, else PDS's (R68) | In the pseudonymised feed `PATIENT.BIRTH_DATE` is generalised (`BIRTH_DAY` set to 1) and `PERSON.DATE_OF_BIRTH` truncated to the 1st of the month. OLIDS already gives `AGE_AT_EVENT` (whole years), `AGE_AT_EVENT_BABY` (HES codes 7001 to 7007 under 1) and `AGE_AT_EVENT_NEONATE` (days, under 28) on each row, and a `PATIENT_AGE_FLAGS` table (flags as at today) |
| (none) | `LDS_IS_DELETED`, `IS_CONFIDENTIAL`, `IS_TEST_PATIENT`, `IS_SPINE_SENSITIVE`: rows a consumer must decide how to treat |

The age findings and the opt-out table bear on stage G3 (OQ81).

## 2. Why its own project

- **More than one consumer.** WNL's models, other ICBs' analysts and LDS's own reporting need
  OLIDS mapped to SNOMED, with corrected dates, keyed by `sk_patient_id`. In this repository
  every one of them would either depend on it or build its own copy, and the copies would diverge:
  the divergence R64 was meant to stop.
- **Its owner and pace differ.** It is LDS data engineering's code, released when OLIDS changes.
  This repository holds partners' definitions, released when a definition is approved.
- **Untrusted SQL (rule 10).** A dbt package would put the cleaning models in this repository's
  graph, and partners' pull request builds would reach raw OLIDS. A separately deployed schema,
  read here by `source()` only, keeps what PR checks can reach as it is.
- **It is not ingestion.** `lds.data-ingestion` and `lds.core.engine` take suppliers' files into raw
  tables; neither touches OLIDS.

One project, not one per dataset: the rules are shared (the date rule applies to every OLIDS table,
the key and the concept map to every table with a patient or a code), and the contract tests and
deployment are one. A dataset moves out only if it gains a different owner.

## 3. How the layers fit

```mermaid
flowchart LR
  raw["DATA_LAKE.OLIDS<br>(LDS outputs)"] --> conformed["conformed layer<br>(own project)"]
  conformed --> src["source('olids', ...)<br>here"]
  src --> defs["definitions"]
  defs --> engine["dpengine and dbt"]
```

The conformed layer reads OLIDS and publishes one schema per source family, with a fixed column
contract, built and tested in its own project. Here, `sources/sources.yml` points `olids.*` at that
schema; on DuckDB the synthetic CSVs in `data/synthetic/olids/` stand in for its output, not for raw
OLIDS. Later, the commissioning tables (R71, nested: `spell.episodes.clinical_coding...`) are
flattened there too.

## 4. The contract this repository needs (placeholder until the conformed layer confirms it)

`olids.observation`, one row per OLIDS observation that is not deleted, whose patient is neither deleted
nor a test patient (confidential and spine-sensitive patients: OQ80), and whose concept maps to SNOMED
(OQ78):

| Column | Meaning | From OLIDS |
| --- | --- | --- |
| `id` | The observation | `OBSERVATION.ID` |
| `patient_id` | The patient entity key: LDS's `sk_patient_id` (R65; the name is OQ79) | `PATIENT.SK_PATIENT_ID`, through `OBSERVATION.PATIENT_ID` |
| `clinical_effective_date` | The clinical date after the R64 rule | `CLINICAL_EFFECTIVE_DATE`, `DATE_RECORDED` |
| `snomed_code` | The SNOMED code the source concept maps to (the map is OQ78) | `OBSERVATION_SOURCE_CONCEPT_ID`, `CONCEPT`, `CONCEPT_MAP` |
| `result_value` | The value as recorded | `RESULT_VALUE` |
| `result_unit` | The unit's code | `RESULT_VALUE_UNITS_SOURCE_CONCEPT_ID`, `CONCEPT` |
| `recorded_date` | When the record was entered | `DATE_RECORDED` (a timestamp in OLIDS) |
| `loaded_at` | When LDS first received the record: `lds_first_seen` (rule 6) | `SOURCE_EXTRACTION_DATE` or `LDS_TRANSFORM_DATETIME` (OQ77) |

These are the names the definitions read today, so the nine frozen OLIDS versions do not change
(R80). On real data they compute what they were approved to compute, from cleaner input: the date
rule and the map change which rows qualify, not the logic. More OLIDS tables (`medication_order`,
`medication_statement`, `patient`, `episode_of_care`, `appointment`; the assessment, section 3)
join the contract as the definitions that need them are written.

## 5. What this changes here

- `dp_clinical_date()` is not built in dpengine: the rule lives in one place, the conformed layer
  (R79 amends R64). Definitions read the corrected `clinical_effective_date`.
- No source is renamed and no definition changes. The placeholders for OLIDS names now name the
  contract above ([placeholders](../placeholders.md)).
- Until the conformed layer ships, the synthetic data stands in for it, as it stood in for OLIDS
  before.
