# Placeholders awaiting confirmation

Names and values that work today but are not final. Each is replaced in one place once confirmed;
remove the row then. Undecided *behaviour* is in [open-questions.md](open-questions.md). This is a
public repository: real account names and ids are confirmed here only once OQ1 and OQ17 decide
where they may live.

| Placeholder | Where | Who confirms | Used for |
| --- | --- | --- | --- |
| The conformed layer's contract for `olids.observation` (`patient_id`, `clinical_effective_date`, `snomed_code`, `result_value`, `result_unit`, `recorded_date`, `loaded_at`; R80) | `sources/sources.yml` (`olids_final.conformed`, R81), `data/synthetic/olids/`; [conformed layer](design/conformed-layer.md), section 4 | LDS data engineering, when the conformed layer publishes it (R79; OQ77 to OQ80) | Every OLIDS definition |
| `sk_patient_id` from OLIDS `PATIENT.SK_PATIENT_ID` as the value of `patient_id` | Conformed layer | LDS data engineering (R65, OQ79) | The patient entity key |
| Commissioning source tables and columns (`sus.apc_spells`, `ecds.attendances`, `css.contacts`) | `sources/sources.yml`, `data/synthetic/` | LDS data engineering; the conformed layer flattens the tables LDS emits (R71, R79), keyed by `sk_patient_id` (R82; order: lds.transform.conformed `docs/datasets.md`) | Hospital, A&E and community definitions |
| `commissioner_code` on `pds.patient_lsoa_history` (PDS's commissioner of residence, derived from the postcode) | `data/synthetic/pds/`, `models/foundation/dp_entitlement_timeline.sql` | LDS data engineering, with the conformed PDS contract (lds.transform.conformed) | Residence in the entitlement timeline (R83) |
| `commissioner_id` (`NEL`, `NCL`, ...) | `governance/subscribers.yml` | LDS data engineering, with the PDS commissioning data | Joining subscribers to the entitlement timeline and `reference.practice_icb` / `lsoa_icb` |
| `accounts` (`NEL_ICB_ACCOUNT`, ...) | `governance/subscribers.yml` | LDS platform team | Matching `CURRENT_ACCOUNT()` to a subscriber in `dp_present` |
| `github_team` (`lds-datapoints-<org>`) | `governance/organisations.yml` | Organisation owner (OQ3) | Review routing, partner-quorum (not built) |
| Organisation codes (`TBC_ODS_*`, `TBC_ONS_*`, `LDS_TBC_*`) and kinds | `governance/organisations.yml` | LDS data engineering (OQ47) | Identifying partner organisations; nothing reads the codes yet |
| GSTT: `commissioner_id: SEL`, account `GSTT_ACCOUNT` | `governance/subscribers.yml` | LDS platform team (R35) | GSTT's presented views |
| NEL `uses: [planning_and_analysis]` (worked example); no uses for the others | `governance/subscribers.yml` | LDS data engineering, from each data sharing agreement (OQ50) | `dp_use_filter`; presented views once the filter is on |
| `filter_presented_by_use: enabled: false` | `governance/platform.yml` | Head of Data Engineering, LDS (OQ50) | `dp_present` |
| `key_set: london` for every subscriber | `governance/subscribers.yml` | LDS data engineering, IG (R39) | Which subscribers share keys |
| Authorities `gstt_peer_review`, `gstt_governance`; `london_cdg` and `onelondon` held by organisation `onelondon` | `governance/authorities.yml`, `governance/organisations.yml` | Head of Data Engineering, LDS; Jack Barker (OQ38) | `validate` |
| `minimum_record`: the fields each assurance level requires | `governance/platform.yml` | Head of Data Engineering, LDS; Jack Barker (OLAF) | `validate` |
| `definition_levels` (`national_body` national, `regional_body` and `lds` london, others local) | `governance/platform.yml` | Head of Data Engineering, LDS (OQ43) | `validate`: definition authority against provenance |
| Citation publishers and fidelity values; `national_evidence: [as_published, equivalent]` | `governance/platform.yml` `citations` | Head of Data Engineering, LDS; Jack Barker (OQ43) | `validate` |
| `default_licence: AGPL-3.0` | `governance/platform.yml` | IG or legal review (OQ45) | The record's licence when a definition names none |
| `repository: PLACEHOLDER (OQ1)` | `governance/platform.yml` | Organisation owner (OQ1) | `export-record` |
| Organisation `nhs_england` (kind `national_body`, ODS code `TBC_ODS_NHSE`) | `governance/organisations.yml` | LDS data engineering (OQ47) | Definition authority for the QOF and PDS phenotypes |
| Amendment `decision_ref` `TBC-F4-ACCOUNTING-PERIODS`, `decided_on` 2026-12-11 | `governance/amendments.yml` | Head of Data Engineering, LDS, with `lds_peer_review` and `nel_peer_review` (OQ65) | Recording the in-place F4 rewrite of two released versions |
| Citations on the QOF, PDS and other definitions (`PLACEHOLDER: version to confirm`), their fidelity, and the minimum-record text on every definition | `models/definitions/**` | Each definition's owner; clinical reviewers (OQ42) | The phenotype pages and `export-record` |
| `@lds-org/lds-datapoints-*` teams | `.github/CODEOWNERS` | Organisation owner (OQ1, OQ3) | Review routing. Inactive until the teams exist |
| `dp_key_salt: dev-salt-not-for-production` | `dbt_project.yml` vars | LDS data engineering, IG | The salted-hash stand-in for the key remap per key set (`dp_remap_key`); to be replaced by the LDS mapping table |
| `dp_as_of_date: 2026-12-01` | `dbt_project.yml` vars | LDS data engineering (OQ9) | Accounting window anchor on dev; the release pipeline passes the build date |
| `LDS_DP_PR_BUILD`, `LDS_DP_BUILD` (roles) | `profiles.yml` defaults | LDS platform team | dbt roles for the `pr`, `uat` and `prod` targets |
| `LDS_DP_PR_WH`, `LDS_DP_WH` (warehouses) | `profiles.yml` defaults | LDS platform team | Warehouses, with a resource monitor on the PR one |
| `LDS_DATAPOINTS` (database), `dp`, `pr_sandbox` (schemas) | `profiles.yml` defaults | LDS platform team | Target database and base schemas |
| `lds-datapoints-uat`, `lds-datapoints-prod` (variable groups); `datapoints-prod` (environment) | `azure-pipelines/` | LDS platform team | Snowflake secrets and the all-partner approval check |
| Quorum rules | `governance/quorum.yml` | Certification board (OQ4, OQ11) | partner-quorum (not built) |
| 500 KB file limit | `.pre-commit-config.yaml` | LDS data engineering | Stops extracts being committed by accident |
| Coverage floor 80% | `engine/pyproject.toml` | LDS data engineering | Only goes up |
| Value sets `qof.diabetes_dx`, `qof.diabetes_resolved` (one code each, version `1`) | `seeds/value_sets/lds/qof/` | Clinical reviewers | Synthetic stand-ins for the QOF clusters |
| Value set codes for the status examples (`lifestyle.*`, `renal.*`, `demographics.death_*`, `maternity.*`, `social.homeless` version 1); `SYN-` codes stand for codes not chosen | `seeds/value_sets/lds/` | Clinical reviewers | Synthetic stand-ins for the smoking, CKD, death, pregnancy and homelessness value sets |
| Source tables and columns `mhsds.care_activities`, `civil_registration.deaths`, `pds.person (date_of_death)`, `sus.apc_spells (discharge_date, discharge_method)`, `ecds.attendances (discharge_status)` | `sources/sources.yml`, `data/synthetic/` | LDS data engineering, with lds.data-ingestion | The death, smoking and CKD examples. Real names come from the ingestion manifests |
| Rank of death sources: civil registration, PDS, GP, admitted care, A&E | `demographics.deceased` | Clinical reviewers (OQ33 for latency) | Which source's date of death wins |
| Example clinical settings: pregnancy expiry 300 days from start, postnatal outcome 42 days, homelessness 365 days from last evidence (version 1 only; version 2 does not expire, R77), CKD `max_regression` of 2 stages within 30 days, smoking transitions (v1 remaps "never smoked" after smoking; draft v2 ignores it, a made-up change to show a new group version) | `models/definitions/lds/`, `status_groups/lds/` | Clinical reviewers | The worked examples |
| `dp_max_status_events: 90` | `tests/test_status_event_depth.sql` | LDS data engineering, after the Snowflake spike | Fails before Snowflake's MAX_RECURSIONS (100 by default) |
| Fidelity values (`as_published`, `equivalent`, `adapted`, `inspired_by`) and citation publisher kinds | `docs/design/olaf-alignment.md` section 7 (configuration from stage D) | Jack Barker for OLAF (OQ43) | How faithful a phenotype is to a cited source |
| Approving authorities: their ids, names, levels, scopes, `owners`, `github_team` (`lds-datapoints-<icb>-cdg`, `-london-cdg`, `-onelondon`), all `established: false`; the level 4 body `onelondon` | `governance/authorities.yml`, `.github/CODEOWNERS` | Head of Data Engineering, LDS; Jack Barker for OLAF (OQ38; R33 for organisations) | `validate` (which approvals are allowed), review routing |
| Approved uses and their minimum levels (`exploratory: 1`, `planning_and_analysis: 3`, `direct_care: 3`) | `governance/platform.yml` (`approved_uses`) | Jack Barker for OLAF (OQ39) | `validate` |
| Minimum level to release (`national: 2`, `london: 2`, `local: 1`), switched off | `governance/platform.yml` (`release_requires_level`) | Head of Data Engineering, LDS (OQ40) | `validate`, when switched on |
| Worked-example approvals (decision refs, evidence links and dates are `PLACEHOLDER`) | `governance/assurance/` | Replaced by real decisions | `dp_assurance`, the catalogue, `engine/tests/test_assurance.py` |
