# The conformed layer: what this repository reads from OLIDS (stage G2)

**Status: adopted, December 2026 (R79 to R82; R64 and R65 amended).** Stage G2 was to rename our
synthetic OLIDS sources to OLIDS's real names. Reading the OLIDS schema showed that a rename is not
enough: OLIDS holds each record's code as the source system's concept, and leaves mapping to SNOMED
to the consumer. Mapping, the clinical date rule (R64), the patient key (R65) and the filtering of
deleted and test records are work every consumer of OLIDS needs, not only this repository. So they
belong in a **conformed layer**, its own project
([`BillWoodNHS/lds.transform.conformed`](https://github.com/BillWoodNHS/lds.transform.conformed), private for now), and this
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

## 3. How the layers fit (R81)

```mermaid
flowchart LR
  olids["OLIDS tables<br>(olids_final)"] --> conformed["olids_final.conformed<br>(conformed layer)"]
  conformed --> pres["olids_final.conformed_pseudo<br>(secure views, allocated)"]
  pres --> subs["subscribers"]
  conformed --> src["source('olids', ...)<br>here"]
  src --> defs["definitions"]
  defs --> engine["dpengine and dbt"]
```

OLIDS is its own dataset, built in `olids_final` by the OLIDS repositories (`olids_share`,
`transform.emis_olids`, `transform.tpp_olids`, `transform.olids_enrichment`) and shared into each
subscriber's account. The conformed layer is handcrafted dbt over it, and its outputs sit **beside
it, in sibling schemas of the same database**: tables in `conformed`, read by pipelines such as this
repository's build, and secure views in `conformed_pseudo`, shared to subscribers with OLIDS's own.
They are presented to end consumers, so they are allocated exactly as OLIDS: today by the same
lookup from `publisher_organisation_code` to the subscribers with an active sharing agreement and
their accounts; later by the engine's derived-row allocation (lds.core.engine Q39), developed in
tandem. A database of its own was considered: allocation would then cross databases, and the
control would be repeated. Pseudonymised only: this repository builds over pseudonymised data.
The details, and what must be built first in which project, are in lds.transform.conformed's
`docs/delivery.md`.

Here, `sources/sources.yml` points `olids.*` at `olids_final.conformed` (the names follow OLIDS's
until the standard naming pattern is agreed); on DuckDB the synthetic CSVs in `data/synthetic/olids/`
stand in for it. Later, the commissioning tables (R71, nested:
`spell.episodes.clinical_coding...`) are conformed beside their own datasets in the same way.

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
| `publisher_organisation_code` | The publisher whose sharing agreements decide who may see the record (added by the conformed layer; not read here yet: OQ82) | `PUBLISHER_ORGANISATION_CODE` |

These are the names the definitions read today, so the nine frozen OLIDS versions do not change
(R80). On real data they compute what they were approved to compute, from cleaner input: the date
rule and the map change which rows qualify, not the logic. More OLIDS tables (`medication_order`,
`medication_statement`, `patient`, `episode_of_care`, `appointment`; the assessment, section 3)
join the contract as the definitions that need them are written.

## 5. The other sources

OLIDS is not the only source this repository needs conformed. PDS (the registration and residence
periods behind the entitlement timeline, and deaths), SUS APC, SUS ECDS, CSDS, MHSDS and the
civil registration of deaths are conformed in the same repository, each beside its own dataset;
the reference mappings (`reference.practice_icb`, `lsoa_icb`) are not. lds.transform.conformed's
`docs/datasets.md` lists each output, what reads it here, and the order proposed: OLIDS, then PDS
(nothing is presented on real data without the entitlement timeline), then SUS APC and ECDS, then
CSDS, MHSDS and deaths.

- **The patient key is the same everywhere (R82):** `sk_patient_id` is issued to LDS by NHS England,
  and every dataset carries the same value under its own column name (in commissioning data, for
  example, "NHS number pseudo"). Conforming it is a rename to `patient_id`. The exception is the CDS
  datasets whose rows carry a dataset-specific `Person_ID` (CSDS, MHSDS and others): the conformed
  layer maps it to `sk_patient_id` through the dataset's `bridging` table, unless NECS has applied
  the mapping already (columns ending " Pseudo"; lds.transform.conformed D11).
- **PDS** holds practice and address relations as history (effective from and to) and the patient's
  details as current state only, so the registration and residence periods conform directly. An
  address relation carries the LSOA and the commissioner PDS derives from the postcode, not the
  postcode. The entitlement timeline takes PDS's commissioner (on current boundaries), until an
  LSOA-to-ICB mapping is established (R83). `source('pds', ...)` reads the conformed tables (R84);
  which account they are in, if commissioning data lands in its own accounts, is OQ84.
- **Allocation:** PDS and the commissioning datasets are ingested by lds.core.engine, which stamps
  each row's allocation. Their conformed tables can be read by this repository's build at once, but
  presented to subscribers only once the engine's derived-row macro exists.

## 6. What this changes here

- `dp_clinical_date()` is not built in dpengine: the rule lives in one place, the conformed layer
  (R79 amends R64). Definitions read the corrected `clinical_effective_date`.
- No source is renamed and no definition changes. The placeholders for OLIDS names now name the
  contract above ([placeholders](../placeholders.md)).
- Until the conformed layer ships, the synthetic data stands in for it, as it stood in for OLIDS
  before.
- This repository reads the conformed tables, not the allocated views, and presents its data points
  by its own entitlement (`dp_present`). Whether a subscriber may see a data point built from records
  whose publisher has no sharing agreement with it is not yet decided: it was deferred as the IG
  decision on publication-based allocation ([lineage](../lineage.md)), and is now OQ82. Record-level
  lineage and the conformed rows' `id` and publisher make it possible later without a rebuild.
