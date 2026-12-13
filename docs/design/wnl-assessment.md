# WNL's models: assessment (stage G1)

**Status: adopted, December 2026 (R63 to R76).** This page assesses the dbt models that analysts in
WNL ICB write today, to decide which become phenotypes here, and of which type. The choices it
needed are recorded as decisions R63 to R76 ([open questions](../open-questions.md)); OQ77 is still
open. Stage G2 corrected section 5 against the OLIDS schema: see [the conformed layer](conformed-layer.md) (R79, R80). Each batch of phenotypes it proposes is its own pull request (stage G2 onwards).

**Source.** `wnl-icb-analytics/dbt-analytics`, public (OGL v3 and MIT, Crown copyright), read at
commit `e46c97e` (12 December 2026). Every model in its `modelling` and `reporting` layers is listed,
with a first classification, in [wnl-inventory.csv](wnl-inventory.csv). That classification comes
from each model's folder and name, so read it as a starting point: the sections below are the
assessment, checked against the models' SQL.

## 1. Summary

- WNL holds about 3,470 models. About 1,900 of them are plumbing this repository does not need: raw and
  staging copies of sources (about 1,400), reference data (about 310), published extracts and
  partner datasets. The rest, 1,563 models, are in the inventory.
- **About 380 distinct phenotypes** stand behind them, most of them OLIDS (GP records):
  - **49 registers**, as status phenotypes (the 23 QOF registers and 26 others), and 9 diagnoses
    with no register;
  - **41 measurements**, such as HbA1c, blood pressure, BMI, eGFR and QRISK;
  - **35 medication groups**, each as an "on treatment" status that expires a set time after the
    last order;
  - **about 90 recorded events**, such as reviews, screening, interventions and "declined" or
    "unsuitable" exceptions, as statuses that expire;
  - **about 150 NICE indicators,** and programme eligibility (flu, COVID, immunisations,
    screening, NHS Health Check), as constellations over those.
- **371 models are snapshots** (`*_by_month`, `pit_*`, `*_snapshot_input`, `*_history`, time series)
  and 41 are "latest" models. Here both become history: periods and events over time, read on any
  date, and `dp_latest`. None needs a phenotype of its own.
- **53 models are profiles or summaries:** several concepts per person in one table
  (`int_ckd_profile`, `fct_person_ltc_summary`). They are inputs to constellations, or a
  [custom view](../future-opportunities.md) (not built).
- **Seven things WNL relies on are not built here** (section 4): age conditions, date-quality rules,
  "known by" history, the patient key, paired measurements, evidence summaries and the population on
  any date. The owner has decided the date rule (R64), the key (R65), blood pressure (R76) and how
  ages are made without storing or revealing a date of birth (R63, R67 to R75); the source names
  are decided too (R71).
- **Sources.** WNL reads OLIDS and the commissioning datasets from a database it calls `DATA_LAKE`.
  The OLIDS tables there are LDS's own (`LDS_SOURCE_RECORD_ID`, `LDS_IS_DELETED`,
  `LDS_TRANSFORM_DATETIME`), so their table and column names are ours. OLIDS leaves mapping codes
  to SNOMED to its consumers, so this repository reads a conformed layer over it, its own project
  (section 5; R79).

## 2. How WNL builds a register, and how it maps here

WNL's CKD register, typical of all of them:

| WNL | What it does | Here |
| --- | --- | --- |
| Code clusters (`get_observations("'CKD_COD', 'CKD1AND2_COD', 'CKDRES_COD'", source='PCD')`), from a combined code set reference: PCD refsets, ECL, OpenCodelists, UKHSA (versioned) | Picks the observations, by cluster | Value sets (`dp_value_set()`, pinned versions; R7, OQ29). The PCD cluster ids are the natural value-set ids; UKHSA's versioned clusters match our pinned versions |
| `include_history=true` (`snomed_history_predecessors`) | Adds retired SNOMED codes that map to the cluster's current codes | Part of building a value set (the ontology project, R7), not of a definition |
| `int_ckd_diagnoses_all`: one row per observation, with flags per cluster | The evidence | A status definition emitting assertions: `renal.ckd_register_gp` |
| `calculate_ckd_register`: stage 3 to 5 code; not downstaged (a later stage 1 to 2 code); not resolved (a later resolved code); same-day codes do not remove it; age 18 or over | The register rule | The status engine's ending rules: a resolved code is a terminating event, downstaging a regression (status-endings.md). The age condition comes from an internal age phenotype (R73) |
| `fct_person_ckd_register` (today), `_by_month`, `pit_ckd_register` (at each month end, as known then) | The register at one date, or at each month end | History: the register's periods, read on any date, and `dp_latest`. "As known then" is not built (OQ63) |
| `earliest_diagnosis_date`, `latest_diagnosis_date`, `latest_resolved_date` | An evidence summary | Engine-made evidence summaries: not built (OQ60) |

The register rules in WNL's macros (`macros/qof_registers`, `macros/ltc_registers`) fall into a few
shapes. Each maps to something the engine has, except age:

| Shape | Registers | Here |
| --- | --- | --- |
| Diagnosis, never ends | CHD, dementia, PAD, stroke and TIA, autism, cerebral palsy, MND, MS, Parkinson's, sickle cell, thalassaemia, osteoarthritis, hypothyroidism, chronic liver disease, NAFLD, gestational diabetes, familial hypercholesterolaemia | Status, terminal |
| Diagnosis, ended by a later resolution | AF, hypertension, diabetes, ADHD, anxiety, learning disability, heart failure | Status, ended by a terminating clinical event |
| Diagnosis since a fixed date | Cancer (from 2003-04-01, never ends), palliative care (from 2008-04-01, ended by a later "no longer indicated" code), depression (latest episode from 2006-04-01, ended by a resolution code; also age 18+) | Status; the date is a filter in the definition, the ending as above |
| Latest coded severity wins | Frailty (mild, moderate, severe) | Status group with ordered values; progression and regression |
| Diagnosis **and** recent treatment | Asthma (medication in 12 months), epilepsy (6 months) | Constellation: diagnosis status and an "on treatment" status that expires |
| From a measurement | Obesity (latest valid BMI 30 or over, 27.5 for some ethnic groups), obesity 2 (BMI in 12 months) | Constellation over the BMI measurement and ethnicity |
| Combined rules over dates | COPD (spirometry within -93 to +186 days of diagnosis after 2023-04-01), osteoporosis (fracture, DXA, by age band) | Constellation, or a hand-written status definition reading the sources |
| Union of registers | CVD (CHD or stroke and TIA), NDH and GDM | Convergence (`any_of`) or constellation |
| **Age at the reference date** | Asthma 5+, RA 16+, diabetes 17+, CKD, depression, epilepsy, obesity, NDH and AKI 18+, osteoporosis 50 to 74 and 75+; children's asthma under 18; learning disability under 14 | Constellation over an internal age phenotype, never published (R73 to R75; not built yet) |

## 3. The catalogue, by family

The proposed ids follow our naming (domain, then concept; a `_gp` component for GP evidence). The
domain names are a proposal for the owner. Every family below needs OLIDS sources beyond
`olids.observation`, in the conformed layer's contract (R79): `medication_order`, `medication_statement`, `patient`, `person`,
`patient_person`, `episode_of_care`, `appointment`.

### 3.1 Registers: status (49)

| WNL | Proposed id | Notes |
| --- | --- | --- |
| QOF: asthma, AF, cancer, CHD, CKD, COPD, CVD, dementia, depression, diabetes, epilepsy, heart failure, hypertension, learning disability, NDH and GDM, obesity, obesity 2, osteoporosis, PAD, palliative care, RA, SMI, stroke and TIA (23) | `qof.<condition>.register`, with a `_gp` component as now (`qof.diabetes.register`, `renal.ckd_register`) | Diabetes and CKD exist (section 6). Asthma, depression, epilepsy, obesity, osteoporosis, RA and NDH and GDM need age (R73 to R75); AF, cancer, CHD, COPD, CVD, dementia, heart failure, hypertension, learning disability, PAD, palliative care, SMI and stroke and TIA have no age condition. Asthma and epilepsy also need a treatment status; obesity, COPD and osteoporosis are constellations |
| Others: ADHD, AKI, anxiety, autism, cerebral palsy, chronic liver disease, children's asthma, familial hypercholesterolaemia, frailty, gestational diabetes, hypothyroidism, learning disability under 14, MND, MS, NAFLD, NDH, osteoarthritis, Parkinson's, sickle cell, thalassaemia, and the NICE variants (26) | `<domain>.<condition>` (for example `neuro.parkinsons`, `mental_health.anxiety`) | Mostly terminal diagnoses: the simplest to build |
| Diagnoses with no register: Down's syndrome, dyslipidaemia, haemorrhagic stroke, liver and pancreatitis, malabsorption, MI, obstructive sleep apnoea, subclinical hypothyroidism, VTE | As above | Inputs to indicators and risk scores |

### 3.2 Measurements (41)

HbA1c, blood glucose, fructosamine; blood pressure (and home or ambulatory); BMI, waist
circumference; cholesterol (total, HDL, LDL, non-HDL, ratio), triglycerides; creatinine, eGFR, urine
ACR; ALT, GGT, bilirubin; haemoglobin, platelets, eosinophils; FeNO, MRC dyspnoea, NYHA class, ejection
fraction category; QRISK, eFI and eFI2, Rockwood, CCMS, stroke risk score; alcohol units and AUDIT
scores; lithium level; time in therapeutic range.

- Type: measurement, id `clinical.<measure>` (as `clinical.body_weight`).
- WNL converts units (HbA1c IFCC and DCCT) and marks invalid values (`is_valid_hba1c`). Here:
  `std_value` in one unit, the conversion as a declared attribute (as `is_converted_from_imperial`).
- WNL's categories (`hba1c_category`, `bmi_category`, `is_hypertensive_range`) are another phenotype
  in disguise ([phenotype views](phenotype-views.md)): a constellation, or a status threshold over a
  measurement ([future opportunity](../future-opportunities.md)).
- Blood pressure is one measurement written as a fraction, with the systolic and diastolic as
  named PMI columns (R76).

### 3.3 Medications: "on treatment" status (35)

ACE inhibitors, ARBs, antihypertensives, beta blockers, diuretics, MRAs, cardiac glycosides;
anticoagulants, antiplatelets, lipid lowering; diabetes drugs, metformin, SGLT2, DPP4, GLP1;
antidepressants, antipsychotics, lithium, valproate, epilepsy drugs; asthma drugs, inhaled and
systemic corticosteroids; PPIs, NSAIDs, levothyroxine, bone sparing, contraceptives, antibacterials,
allergy.

- Type: status `medication.<group>`, true from each order, with `expiry: {days: N, from:
  last_evidence}` (status-endings.md, section 3.7). N comes from the rule that uses it (6 or 12
  months in QOF and NICE); one phenotype per window where they differ.
- Polypharmacy (count of current repeat medicines) is an accounting phenotype.
- Source: `olids.medication_order` (and `medication_statement` for repeats), by BNF code or SNOMED
  value set.

### 3.4 Recorded events and exceptions: status with expiry (about 90)

Reviews (medication, structured medication, asthma, LTC, SMI care plan, foot, retinal, dental),
screening and its prompts (bowel, breast, cervical), referrals (pulmonary rehab, weight management),
advice and interventions (smoking, alcohol, weight), "declined" and "unsuitable" codes, contraindications.

- Type: status with expiry from the last record (`expiry: {days: N, from: last_evidence}`: true
  while it keeps being recorded), the window set by the indicator that reads it. The engine has
  this; no released definition uses it now that homelessness no longer expires (R77). Pregnancy uses the other clock, a fixed time from the start
  (`maternity.pregnancy_gp`).
- Exceptions ("declined", "unsuitable") are their own status phenotypes, read by the indicator's
  constellation, rather than attributes of what they except.

### 3.5 Person attributes: status and relational

| WNL | Here |
| --- | --- |
| Ethnicity (several rule sets: QOF, cardiometabolic risk, latest) | Status group `ethnicity`, latest record wins |
| Gender, main language | Status; or demographics from PDS |
| Housebound, hospice, care home, homeless, carer, looked after child, pregnancy, alcohol status, smoking status | Status (homeless, pregnancy and smoking exist) |
| Registrations (`int_patient_registrations`) | Relational: `pds.registered_practice` exists; an OLIDS registration point from `episode_of_care` would be a second source |
| Geography (LSOA, ward, borough) | Relational: patient to LSOA, `many_to_one` |
| Deceased | Exists (`demographics.deceased`, a convergence of five sources) |
| Age, date of birth (`dim_person_age`, `dim_person_birth_death`) | No date of birth (R63): an internal age phenotype (R73), whole-year age in the PMI (R69) |
| Type 1 opt-out, national data opt-out, secondary use allowed | Opt-outs apply by purpose of use, at the subscription or after it (R66). The type 1 opt-out is built as a status phenotype; nothing applies it yet |

### 3.6 Indicators, programmes and segments: constellation (about 150 indicators)

- **NICE indicators** (`fct_person_*_indNNN`): each has a population (registers, age, exceptions)
  and a numerator (a measurement in range, a treatment in a window, a review recorded). Each is a
  constellation reading those phenotypes. The combined tables (`*_nice_indicators`) are custom views.
- **Programmes:** flu and COVID eligibility (about 40 risk-group models, each a status or a
  constellation), vaccinations given or declined (status, expiry per season), childhood and adult
  immunisations (dose counts: accounting; schedule complete: constellation), screening (status
  with expiry), NHS Health Check eligibility, valproate, tirzepatide cohorts, LTC LCS case finding.
- **Segments:** population segments and complex adults and children: constellations, as
  `nel.segmentation.diabetes_frequent_ae` is.
- WNL computes these "as at" each month end. Here a constellation's result holds from `valid_from` to
  `valid_to`, so it is read on any date.

### 3.7 Commissioning activity: sources and accounting

The acute, community and mental health models (`int_sus_*`, `int_csds_*`, `int_mhsds_*`, about 90)
are source modelling: encounters, diagnoses and procedures from SUS APC, OP, ECDS, CSDS and MHSDS.
Their sources are flattened by the conformed layer (R79), then they become evidence for status phenotypes (hospital diagnoses,
as `qof.diabetes.sus` is) and accounting phenotypes (activity counts, as
`urgent_care.ae_attendances_12m` is). Contract monitoring, cost indices, cancer waiting times and data
quality reports are about services, not patients: not phenotypes.

## 4. What WNL relies on that is not built here

| Gap | WNL | Proposal | Decision |
| --- | --- | --- | --- |
| **Age conditions** | 13 registers set an age at the reference date (or at death): 5+, 16+, 17+, 18+, 50 to 74, 75+, under 18, under 14; WNL ages people from an approximate birth date (the middle of the birth month) | No date of birth is stored (R63). Flags and bands only (R67), from the GP date of birth, else PDS's taken as mid-month and flagged approximate (R68); age in whole years in the PMI (R69); a guard (R70). An internal age phenotype, never published, read by each register's constellation; an age takes effect from the 1st of the month after the birthday (R72; warning: users will want more exactness) | R63, R67 to R75 |
| **Date-quality rules** | A clinical date later than its recorded date becomes the recorded date; a missing clinical date becomes 1900-01-01; recorded dates before 1900 are migration placeholders (`observation_clinical_date`) | Decided (R64): the same rule, in the conformed layer (R79), which publishes the corrected date | R64, R79 |
| **"Known by" history** | `pit_*` registers count a record at a date only once both its clinical date and its recorded date are on or before it | As-known reproducibility is open (known gaps, item 9; OQ63). WNL's rule is a worked answer to compare | OQ63 |
| **Patient key** | WNL keys everything by OLIDS `person_id` (one person across practices), read through `patient_person` | Decided (R65): `sk_patient_id`, LDS's pseudonym of the NHS number, from OLIDS `PATIENT` (corrected in G2), applied by the conformed layer | R65, R79 |
| **Paired measurements** | Blood pressure pairs systolic and diastolic within one reading by `parent_observation_id` (99.7%), falling back to the date; one reading per day, the lowest systolic | Decided (R76): one measurement as a fraction, systolic over diastolic, every reading kept; named PMI columns | R76 |
| **Evidence summaries** | Every register: first and last diagnosis dates, last resolved date, codes | Engine-made summaries (OQ60): WNL's models confirm the need | OQ60 |
| **Population on a date** | `*_by_month` models apply registration and life status at each month end | The current patients exist only for `dp_as_of_date` (stage F5). History plus the entitlement timeline answers it, but no generated object does | [Future opportunity](../future-opportunities.md) |

## 5. Sources (input to stage G2)

WNL's source files are generated from the warehouse (`models/sources/auto_*.yml`) and name every
table and column. Those under `DATA_LAKE.OLIDS` are LDS outputs.

**Corrected in stage G2.** G1 took the OLIDS column names below from WNL's source files. The OLIDS
schema (`NHSISL/LondonDataService.docs`) shows that `MAPPED_CONCEPT_CODE` and the unit columns are
WNL's own: OLIDS holds each code as the source system's concept (`OBSERVATION_SOURCE_CONCEPT_ID`,
read through `CONCEPT` and mapped through `CONCEPT_MAP`), and `SK_PATIENT_ID` is on `PATIENT`. So
the definitions here read a conformed layer, not OLIDS itself, and keep their column names (R79,
R80); [the conformed layer](conformed-layer.md) gives the contract and where each column comes from.

| Our name (the conformed contract, R80) | OLIDS (`DATA_LAKE.OLIDS`) |
| --- | --- |
| `olids.observation.snomed_code` | `OBSERVATION.OBSERVATION_SOURCE_CONCEPT_ID`, mapped to SNOMED (OQ78) |
| `olids.observation.recorded_date` | `OBSERVATION.DATE_RECORDED` |
| `olids.observation.result_unit` | `OBSERVATION.RESULT_VALUE_UNITS_SOURCE_CONCEPT_ID` |
| `olids.observation.loaded_at` | `SOURCE_EXTRACTION_DATE` or `LDS_TRANSFORM_DATETIME` (OQ77) |
| `olids.observation.patient_id` | `PATIENT.SK_PATIENT_ID` (R65, OQ79) |
| (not in the contract yet) | `LDS_IS_DELETED`, `IS_CONFIDENTIAL` (OQ80), `PARENT_OBSERVATION_ID` (R76), `PERSON_ID`, `AGE_AT_EVENT` (OQ81) |

The commissioning sources (`DATA_LAKE.SUS_UNIFIED_APC`, `_OP`, `_ECDS`, `PDS`, `DEATHS`, `CSDS`,
`MHSDS`) are nested tables (`spell.episodes.clinical_coding.diagnosis.icd`). They are the tables LDS
emits today and will emit from the new ingestion engine (R71): the conformed layer flattens them
(R79).

## 6. What exists here already

| Here | WNL |
| --- | --- |
| `qof.diabetes.register` (GP, SUS and CSDS, any one) | `fct_person_diabetes_register` (GP only, age 17+, type) |
| `renal.ckd_register`, `renal.ckd_stage` | `fct_person_ckd_register`, `int_ckd_lab_classification` |
| `lifestyle.smoking` | `fct_person_smoking_status`, `int_smoking_status_*` |
| `clinical.body_weight` | `int_nice_weight_profile` (weight within BMI models) |
| `demographics.deceased` | `int_patient_deceased_status`, `dim_person_birth_death` |
| `pds.registered_practice` | `int_patient_registrations` |
| `maternity.pregnancy.gp`, `social.homeless.gp` | `fct_person_pregnancy_status`, `dim_person_homeless` |
| `urgent_care.ae_attendances_12m` | `fct_person_sus_uec_recent` |

Ours are worked examples with placeholder value sets; none has been compared with WNL's or QOF's
figures.

## 7. Proposed order (stage G2 onwards)

1. **G2, sources (done as a decision, R79 and R80):** a conformed layer, its own project, maps OLIDS
   to SNOMED, applies the date rule (R64) and the key (R65), and later flattens the commissioning
   tables (R71); definitions here read its contract under their current names
   ([conformed-layer.md](conformed-layer.md)).
2. **G3, foundations:** age flags and bands and the PMI age (R67 to R75): the internal age phenotype in a
   transient table, the age bands, the PMI age and the guard; ethnicity; the type 1 opt-out
   status (R66); the medication groups the QOF registers need (asthma, epilepsy).
3. **G4, QOF registers:** the 21 not built, each with a worked example, checked against WNL's rules
   above. WNL compares its registers with published QOF figures: that comparison is the acceptance
   test (OLAF assurance).
4. **G5, measurements:** HbA1c, blood pressure (R76, with named PMI columns), BMI, cholesterol, eGFR
   and ACR, and the recorded events the first indicators need.
5. **G6, a first set of NICE indicators** as constellations, to prove the pattern.

The other registers, programmes and segments follow in batches by owner request.
